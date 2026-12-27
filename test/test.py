import os
import psse34
import psspy
psspy.psseinit()

_i = psspy.getdefaultint()
_f = psspy.getdefaultreal()

psspy.read(0,"machine.raw")
psspy.dyre_new([1,1,1,1],"machine.dyr","conec.flx","conet.flx","")
psspy.dynamics_solution_param_2([_i,_i,_i,_i,_i,_i,_i,_i],[_f,_f, 0.001,_f,_f,_f,_f,_f])
psspy.save("machine.sav")
psspy.snap(sfile="machine.snp")

os.system("compila.bat")

psspy.pssehalt_2()
psspy.psseinit()

psspy.case("machine.sav")
psspy.rstr(sfile="machine.snp")
psspy.addmodellibrary("usrdll.dll")
psspy.cong(0)
psspy.estr_open_circuit_test(0, 0.02,"erun.outx")
psspy.erun( 10.0,0,0,0)

