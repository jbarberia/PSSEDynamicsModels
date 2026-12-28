!------------------------------------------------------------------------------
! RELE59 - Sobretension con temporizado
! Generado por el editor de modelos para PSSE 36. Los cambios se hacen en el diagrama.
!
! USRMDL IC=505 IT=2  NICON=0 NCON=2 NSTATE=0 NVAR=3
!   CON(J)       VMAX           Umbral (pu)
!   CON(J+1)     TD             Temporizado (s)
!   VAR(L)       LOGICA.DESDE   Memoria de LOGICA
!   VAR(L+1)     LOGICA.HECHO   Memoria de LOGICA
!   VAR(L+2)     LOGICA.ULTIMO  Tiempo del ultimo paso
!------------------------------------------------------------------------------
!DEC$ OBJCOMMENT LIB:"psseng.lib"
SUBROUTINE RELE59(MC, ISLOT)

   USE PSSDM
   USE ELEMBLOCKS

   IMPLICIT NONE

   INTEGER MC, ISLOT, J, K, L, M, IB, IERR, N
   INTEGER MODE
   REAL AUX
   REAL V_VT

   MODE = GET_MODE()
   IF (MODE == 8) THEN
      CALL SET_CON_DSCRPT('VMAX: Umbral (pu)', 1)
      CALL SET_CON_DSCRPT('TD: Temporizado (s)', 2)
      CALL SET_VAR_DSCRPT('LOGICA.DESDE: Memoria de LOGICA', 1)
      CALL SET_VAR_DSCRPT('LOGICA.HECHO: Memoria de LOGICA', 2)
      CALL SET_VAR_DSCRPT('LOGICA.ULTIMO: Tiempo del ultimo paso', 3)
      RETURN
   END IF

   J = GET_STRTCCT(1, ISLOT)
   K = GET_STRTCCT(2, ISLOT)
   L = GET_STRTCCT(3, ISLOT)
   M = GET_STRTCCT(4, ISLOT)
   IB = GET_NUMTRM(MC)

   IF (MODE <= 4) THEN
      IF (IB <= 0) RETURN
      IF (GET_MIDTRM()) THEN
         CALL NOTMID
         RETURN
      END IF
   END IF

   SELECT CASE (MODE)
   CASE (1)      ! condiciones iniciales
      V_VT = GET_ETERM(MC)
      CALL BLQ_LOGICA(1, V_VT)
      CALL SET_VAR(GET_TIME(), L+2)
   CASE (2)      ! derivadas
      V_VT = GET_ETERM(MC)
   CASE (3)      ! salidas: van en el T-ENTRY, TELE59
      RETURN
   CASE (4)      ! cantidad de estados
   CASE (5)      ! DOCU
      CALL docuHeading
      CALL SHOW_MODEL_INDICIES(0, 0, J, J+1, 0, 0, L, L+2, 0, 0)
      WRITE(DBUF01, '(3X,A,T24,G14.6)') 'VMAX', GET_CON(J)
      CALL REPORTS(GET_IPRT(), DBUF01, 1)
      WRITE(DBUF01, '(3X,A,T24,G14.6)') 'TD', GET_CON(J+1)
      CALL REPORTS(GET_IPRT(), DBUF01, 1)
   CASE (6)      ! DYDA
      WRITE(DBUF01, '(I7,A,A,A)') NUMBUS(ABS(IB)), ' ''USRMDL'' ''', TRIM(GET_MACHID(MC)), ''' ''RELE59'' 505 2 0 2 0 3'
      CALL REPORTS(GET_IPRT(), DBUF01, 1)
      DO N = 0, 1, 5
         WRITE(DBUF01, '(7X,5(G15.8,1X))') (GET_CON(J+IERR), IERR = N, MIN(N + 4, 1))
         CALL REPORTS(GET_IPRT(), DBUF01, 1)
      END DO
      WRITE(DBUF01, '(7X,A)') '/'
      CALL REPORTS(GET_IPRT(), DBUF01, 1)
   END SELECT

CONTAINS

   SUBROUTINE AVISA(TEXTO)
      CHARACTER(LEN=*), INTENT(IN) :: TEXTO
      WRITE(DBUF01, '(A,I7,1X,A,A,F9.4,2A)') ' RELE59 en ', NUMBUS(ABS(IB)), TRIM(GET_MACHID(MC)), ' t =', GET_TIME(), &
         ': ', TEXTO
      CALL REPORTS(GET_IPRT(), DBUF01, 1)
   END SUBROUTINE AVISA

   SUBROUTINE DISPARA_MAQUINA(NB, ID)
      ! no hace nada si la maquina ya esta fuera de servicio
      USE MODSHR, ONLY: GENTRP
      INTEGER, INTENT(IN) :: NB
      CHARACTER(LEN=*), INTENT(IN) :: ID
      CHARACTER(LEN=2) :: CK
      INTEGER :: ESTADO, IE
      EXTERNAL MACINT
      CK = ID
      ESTADO = 0
      CALL MACINT(NB, CK, 'STATUS', ESTADO, IE)
      IF (IE /= 0 .OR. ESTADO == 0) RETURN
      CALL GENTRP(NB, CK)
   END SUBROUTINE DISPARA_MAQUINA

   SUBROUTINE DESCONECTA_BARRA(NB)
      USE MODSHR, ONLY: BSDSCN1
      INTEGER, INTENT(IN) :: NB
      INTEGER :: IX
      EXTERNAL BSSQNC
      IX = 0
      CALL BSSQNC(NB, IX)
      IF (IX <= 0) RETURN
      IF (GET_JCODE(IX) > 3) RETURN
      CALL BSDSCN1(NB)
   END SUBROUTINE DESCONECTA_BARRA

   SUBROUTINE BLQ_LOGICA(ACCION, V)
      IMPLICIT NONE
      INTEGER, INTENT(IN) :: ACCION
      REAL, INTENT(INOUT) :: V
      REAL :: DESDE
      REAL :: HECHO
      REAL :: TD
      REAL :: VMAX
      REAL :: TIEMPO, DT
      INTEGER :: BARRA
      CHARACTER(LEN=2) :: MAQUINA
      TIEMPO = GET_TIME()
      DT = GET_DELT()
      BARRA = NUMBUS(ABS(IB))
      MAQUINA = GET_MACHID(MC)
      TD = GET_CON(J+1)
      VMAX = GET_CON(J)
      DESDE = GET_VAR(L)
      HECHO = GET_VAR(L+1)
      SELECT CASE (ACCION)
      CASE (1)      ! inicio
         BLOCK
            DESDE = -1.0
            HECHO = 0.0
         END BLOCK
      CASE (3)      ! paso
         BLOCK
            ! arranca al pasar el umbral y actua al cumplirse el tiempo
            IF (V > VMAX) THEN
               IF (DESDE < 0.0) DESDE = TIEMPO
               IF (TIEMPO - DESDE >= TD - 0.5*DT .AND. HECHO == 0.0) THEN
                  CALL AVISA('actua por sobretension')
                  CALL DISPARA_MAQUINA(1, '1')
                  HECHO = 1.0
               END IF
            ELSE
               DESDE = -1.0
            END IF
         END BLOCK
      END SELECT
      IF (ACCION == 1 .OR. ACCION == 3) THEN
         CALL SET_VAR(DESDE, L)
         CALL SET_VAR(HECHO, L+1)
      END IF
   END SUBROUTINE BLQ_LOGICA

END SUBROUTINE RELE59

SUBROUTINE TELE59(MC, ISLOT)
   ! T-ENTRY: PSSE lo llama apenas resuelta la red (IT=2)

   USE PSSDM
   USE ELEMBLOCKS

   IMPLICIT NONE

   INTEGER MC, ISLOT, J, K, L, M, IB, IERR, N
   INTEGER MODE
   REAL AUX
   REAL V_VT

   MODE = GET_MODE()
   IF (MODE /= 3 .OR. .NOT. GET_IFLAG()) RETURN
   J = GET_STRTCCT(1, ISLOT)
   K = GET_STRTCCT(2, ISLOT)
   L = GET_STRTCCT(3, ISLOT)
   M = GET_STRTCCT(4, ISLOT)
   IB = GET_NUMTRM(MC)

   IF (IB <= 0) RETURN

   V_VT = GET_ETERM(MC)
   IF (GET_TIME() > GET_VAR(L+2)) THEN
      CALL SET_VAR(GET_TIME(), L+2)
      CALL BLQ_LOGICA(3, V_VT)
   END IF

CONTAINS

   SUBROUTINE AVISA(TEXTO)
      CHARACTER(LEN=*), INTENT(IN) :: TEXTO
      WRITE(DBUF01, '(A,I7,1X,A,A,F9.4,2A)') ' RELE59 en ', NUMBUS(ABS(IB)), TRIM(GET_MACHID(MC)), ' t =', GET_TIME(), &
         ': ', TEXTO
      CALL REPORTS(GET_IPRT(), DBUF01, 1)
   END SUBROUTINE AVISA

   SUBROUTINE DISPARA_MAQUINA(NB, ID)
      ! no hace nada si la maquina ya esta fuera de servicio
      USE MODSHR, ONLY: GENTRP
      INTEGER, INTENT(IN) :: NB
      CHARACTER(LEN=*), INTENT(IN) :: ID
      CHARACTER(LEN=2) :: CK
      INTEGER :: ESTADO, IE
      EXTERNAL MACINT
      CK = ID
      ESTADO = 0
      CALL MACINT(NB, CK, 'STATUS', ESTADO, IE)
      IF (IE /= 0 .OR. ESTADO == 0) RETURN
      CALL GENTRP(NB, CK)
   END SUBROUTINE DISPARA_MAQUINA

   SUBROUTINE DESCONECTA_BARRA(NB)
      USE MODSHR, ONLY: BSDSCN1
      INTEGER, INTENT(IN) :: NB
      INTEGER :: IX
      EXTERNAL BSSQNC
      IX = 0
      CALL BSSQNC(NB, IX)
      IF (IX <= 0) RETURN
      IF (GET_JCODE(IX) > 3) RETURN
      CALL BSDSCN1(NB)
   END SUBROUTINE DESCONECTA_BARRA

   SUBROUTINE BLQ_LOGICA(ACCION, V)
      IMPLICIT NONE
      INTEGER, INTENT(IN) :: ACCION
      REAL, INTENT(INOUT) :: V
      REAL :: DESDE
      REAL :: HECHO
      REAL :: TD
      REAL :: VMAX
      REAL :: TIEMPO, DT
      INTEGER :: BARRA
      CHARACTER(LEN=2) :: MAQUINA
      TIEMPO = GET_TIME()
      DT = GET_DELT()
      BARRA = NUMBUS(ABS(IB))
      MAQUINA = GET_MACHID(MC)
      TD = GET_CON(J+1)
      VMAX = GET_CON(J)
      DESDE = GET_VAR(L)
      HECHO = GET_VAR(L+1)
      SELECT CASE (ACCION)
      CASE (1)      ! inicio
         BLOCK
            DESDE = -1.0
            HECHO = 0.0
         END BLOCK
      CASE (3)      ! paso
         BLOCK
            ! arranca al pasar el umbral y actua al cumplirse el tiempo
            IF (V > VMAX) THEN
               IF (DESDE < 0.0) DESDE = TIEMPO
               IF (TIEMPO - DESDE >= TD - 0.5*DT .AND. HECHO == 0.0) THEN
                  CALL AVISA('actua por sobretension')
                  CALL DISPARA_MAQUINA(1, '1')
                  HECHO = 1.0
               END IF
            ELSE
               DESDE = -1.0
            END IF
         END BLOCK
      END SELECT
      IF (ACCION == 1 .OR. ACCION == 3) THEN
         CALL SET_VAR(DESDE, L)
         CALL SET_VAR(HECHO, L+1)
      END IF
   END SUBROUTINE BLQ_LOGICA

END SUBROUTINE TELE59
