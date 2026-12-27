import json
from app.blocks import (
    GainBlock, SumBlock, IntegratorBlock, FirstOrderLagBlock, 
    WashoutBlock, LeadLagBlock, PIBlock, PIDBlock, InputBlock, OutputBlock
)

BLOCK_CLASSES = {
    "GAIN": GainBlock,
    "SUM": SumBlock,
    "INTEGRATOR": IntegratorBlock,
    "LAG 1": FirstOrderLagBlock,
    "WASHOUT": WashoutBlock,
    "LEAD LAG": LeadLagBlock,
    "PI": PIBlock,
    "PID": PIDBlock,
    "INPUT": InputBlock,
    "OUTPUT": OutputBlock
}

class GraphResolver:
    def __init__(self, diagram_data):
        self.blocks = {b['id']: b for b in diagram_data['blocks']}
        self.connections = diagram_data['connections']
        self.adj = {b_id: [] for b_id in self.blocks}
        self.in_degree = {b_id: 0 for b_id in self.blocks}
        
        # Build adjacency list and track inputs per block
        self.inputs_map = {b_id: {} for b_id in self.blocks} # block_id -> {port_index: from_block_id}

        for conn in self.connections:
            u, v = conn['from_block'], conn['to_block']
            self.adj[u].append(v)
            self.in_degree[v] += 1
            self.inputs_map[v][conn['to_port_index']] = u

    def get_execution_order(self):
        """
        Topological Sort (Kahn's Algorithm).
        """
        queue = [b_id for b_id, deg in self.in_degree.items() if deg == 0]
        order = []
        in_degree = dict(self.in_degree)
        
        while queue:
            u = queue.pop(0)
            order.append(u)
            for v in self.adj[u]:
                in_degree[v] -= 1
                if in_degree[v] == 0:
                    queue.append(v)
        
        if len(order) < len(self.blocks):
            # Fallback for cycles or disconnected components
            remaining = [b_id for b_id in self.blocks if b_id not in order]
            order.extend(remaining)
            
        return order

def get_block_output_var(block_id):
    return f"V_{block_id}"

MODEL_TYPES = {
    "USRMDL": {"args": "MC, ISLOT", "index_fn": "STRTIN"},
    "USRLOD": {"args": "I, ISLOT", "index_fn": "LODIN"},
    "USRLODC": {"args": "I, ISLOT", "index_fn": "LODIN"},
    "USRREL": {"args": "I, ISLOT", "index_fn": "RELIN"},
    "USRAUX": {"args": "I, ISLOT", "index_fn": "AUXIN"},
    "USRFCT": {"args": "I, ISLOT", "index_fn": "FCTIN"},
    "USRDCL": {"args": "I, ISLOT", "index_fn": "DCLIN"},
    "USRSWS": {"args": "I, ISLOT", "index_fn": "SWSIN"},
    "USRSWS2": {"args": "I, ISLOT", "index_fn": "SWSIN"},
    "USRBRN": {"args": "I, ISLOT", "index_fn": "BRNIN"},
    "USR2WT": {"args": "I, ISLOT", "index_fn": "TR2IN"},
    "USR3WT": {"args": "I, ISLOT", "index_fn": "TR3IN"},
    "USRBUS": {"args": "I", "index_fn": "BUSIN"}
}

def generate_fortran_block_code(block, inputs_map, all_blocks, mode, k_idx, con_idx=0):
    b_type = block['type']
    b_id = block['id']
    cfg = dict(block['config'])
    cfg['block_type'] = b_type
    if 'type' not in cfg:
        cfg['type'] = b_type
    cfg['block_id'] = b_id
    
    # Resolve input variables
    inputs = inputs_map.get(b_id, {})
    in_vars = {}
    for i in range(10):
        from_id = inputs.get(i)
        in_vars[i] = get_block_output_var(from_id) if from_id else "0.0"

    out_var = get_block_output_var(b_id)
    first_input_id = inputs.get(0)
    target_in_var = get_block_output_var(first_input_id) if first_input_id else None

    cls = BLOCK_CLASSES.get(b_type)
    if not cls:
        return [f"! Unknown block type: {b_type}"]

    if mode == 1:
        return cls.get_mode1_code(cfg, out_var, target_in_var, k_idx)
    elif mode == 2:
        return cls.get_mode2_code(cfg, in_vars, out_var, k_idx)
    elif mode == 3:
        return cls.get_mode3_code(cfg, in_vars, out_var, k_idx)
    elif mode == 8:
        return cls.get_mode8_code(cfg, con_idx)
    
    return []

import os

def translate_to_fortran(diagram_data):
    resolver = GraphResolver(diagram_data)
    order = resolver.get_execution_order()
    model_name = diagram_data.get("model_name", "USUARIO")
    model_type = diagram_data.get("model_type", "USRMDL")
    type_info = MODEL_TYPES.get(model_type, MODEL_TYPES["USRMDL"])
    
    # Pre-calculate state indices
    block_k_indices = {}
    current_k = 0
    state_blocks = ["INTEGRATOR", "PI", "LAG 1", "WASHOUT", "LEAD LAG", "PID"]
    for block_id in order:
        block = resolver.blocks[block_id]
        if block['type'] in state_blocks:
            block_k_indices[block_id] = f"K+{current_k}"
            current_k += 1
    total_states = current_k

    # Generate mode-specific code
    mode_codes = {1: [], 2: [], 3: [], 8: []}
    
    # Track CON indices for Mode 8
    con_counts = {
        "GAIN": 1,
        "INTEGRATOR": 1,
        "PI": 2,
        "LAG 1": 2,
        "WASHOUT": 2,
        "LEAD LAG": 3,
        "PID": 4,
    }
    con_offsets = {}
    curr_con = 0
    for block_id in order:
        block = resolver.blocks[block_id]
        b_type = block['type']
        con_offsets[block_id] = curr_con
        curr_con += con_counts.get(b_type, 0)

    for m in [1, 2, 3, 8]:
        current_order = list(reversed(order)) if m == 1 else order
        for block_id in current_order:
            block = resolver.blocks[block_id]
            k_idx = block_k_indices.get(block_id, "0")
            c_idx = con_offsets.get(block_id, 0)
            lines = generate_fortran_block_code(block, resolver.inputs_map, resolver.blocks, m, k_idx, con_idx=c_idx)
            mode_codes[m].extend(lines)

    # Prepare variable lists
    all_vars = [get_block_output_var(b_id) for b_id in order]
    integers = "I, ISLOT, J, K, L, M, IERR" if "ISLOT" in type_info["args"] else "I, J, K, L, M, IERR"
    reals = ", ".join(all_vars) if all_vars else ""

    # Load Template
    template_path = os.path.join(os.path.dirname(__file__), "TEMPLATE.f90")
    with open(template_path, "r") as f:
        template = f.read()

    # Replacements
    result = template.replace("%model_name%", model_name)
    result = result.replace("%parameters%", type_info["args"])
    
    # Check if index_fn takes 1 or 2 arguments
    index_fn = type_info["index_fn"]
    has_islot = "ISLOT" in type_info["args"]
    for i in range(1, 5):
        call_str = f"{index_fn}({i}, ISLOT)" if has_islot else f"{index_fn}({i})"
        result = result.replace(f"%index_call_{i}%", call_str)
    
    # Replace %% tags sequentially (First is INTEGER, Second is REAL)
    result = result.replace("%%", integers, 1)
    result = result.replace("%%", reals, 1)

    result = result.replace("%mode_1%", "\n        ".join(mode_codes[1]))
    result = result.replace("%mode_2%", "\n        ".join(mode_codes[2]))
    result = result.replace("%mode_3%", "\n        ".join(mode_codes[3]))
    result = result.replace("%mode_8%", "\n        ".join(mode_codes[8]))
    
    # Update Case(4) with total states
    result = result.replace("NINTEG, K+1", f"NINTEG, K + {total_states - 1 if total_states > 0 else 0}")

    with open(f"{model_name}.f90", "w") as f:
        f.write(result)
        
    return result



def get_model_con_values(diagram_data):
    """
    Extrae la lista ordenada de valores para los parámetros CON definidos en el diagrama.
    Retorna una lista de tuplas (nombre_parametro, valor_str).
    """
    resolver = GraphResolver(diagram_data)
    order = resolver.get_execution_order()
    con_list = []
    
    for block_id in order:
        block = resolver.blocks[block_id]
        b_type = block['type']
        cfg = block.get('config', {})
        
        if b_type == "GAIN":
            val = cfg.get("gain", "1.0")
            con_list.append((f"{block_id} GAIN", val))
        elif b_type == "INTEGRATOR":
            val = cfg.get("ti", "1.0")
            con_list.append((f"{block_id} TI", val))
        elif b_type == "LAG 1":
            con_list.append((f"{block_id} KI", cfg.get("ki", "1.0")))
            con_list.append((f"{block_id} TI", cfg.get("ti", "1.0")))
        elif b_type == "WASHOUT":
            con_list.append((f"{block_id} KI", cfg.get("ki", "1.0")))
            con_list.append((f"{block_id} TI", cfg.get("ti", "1.0")))
        elif b_type == "LEAD LAG":
            con_list.append((f"{block_id} KI", cfg.get("ki", "1.0")))
            con_list.append((f"{block_id} T1", cfg.get("t1", "1.0")))
            con_list.append((f"{block_id} T2", cfg.get("t2", "1.0")))
        elif b_type == "PI":
            con_list.append((f"{block_id} KP", cfg.get("kp", "1.0")))
            con_list.append((f"{block_id} KI", cfg.get("ki", "1.0")))
        elif b_type == "PID":
            con_list.append((f"{block_id} KP", cfg.get("kp", "1.0")))
            con_list.append((f"{block_id} KI", cfg.get("ki", "1.0")))
            con_list.append((f"{block_id} KD", cfg.get("kd", "1.0")))
            con_list.append((f"{block_id} TD", cfg.get("td", "0.1")))
            
    return con_list


def generate_dyr(diagram_data, bus_id=None, machine_id=None, save_file=True):
    """
    Genera el registro .dyr correspondiente al modelo de dinámica para PSS/E.
    Formato estándar PSS/E:
    IBUS 'MODEL_NAME' ID CON_1 CON_2 ... CON_N /
    """
    model_name = diagram_data.get("model_name", "USUARIO").strip() or "USUARIO"
    bus = str(bus_id if bus_id is not None else diagram_data.get("bus_id", "1")).strip() or "1"
    mach = str(machine_id if machine_id is not None else diagram_data.get("machine_id", "1")).strip() or "1"
    # Formatear el identificador de máquina con comillas si no las tiene ya
    clean_mach = mach.replace("'", "")
    
    con_entries = get_model_con_values(diagram_data)
    
    # Formatear los valores de CON como números de punto flotante o literales
    formatted_con_vals = []
    for name, val in con_entries:
        try:
            f_val = float(val)
            formatted_con_vals.append(f"{f_val:.4f}")
        except (ValueError, TypeError):
            formatted_con_vals.append(str(val))
            
    # Construcción de la línea de texto DYR
    # Por legibilidad y límite de columnas PSS/E, podemos agrupar de hasta 5 o 6 valores por línea
    header = f"{bus} '{model_name}' '{clean_mach}'"
    if not formatted_con_vals:
        dyr_text = f"{header} /"
    else:
        con_lines = []
        chunk_size = 5
        # Primer renglón
        first_chunk = formatted_con_vals[:chunk_size]
        con_lines.append(f"{header}   " + "   ".join(first_chunk))
        
        # Renglones subsiguientes
        for i in range(chunk_size, len(formatted_con_vals), chunk_size):
            chunk = formatted_con_vals[i:i+chunk_size]
            con_lines.append("       " + "   ".join(chunk))
            
        con_lines[-1] += " /"
        dyr_text = "\n".join(con_lines)

    if save_file:
        with open(f"{model_name}.dyr", "w") as f:
            f.write(dyr_text + "\n")
            
    return dyr_text


def generate_code(diagram_data):
    return translate_to_fortran(diagram_data)

