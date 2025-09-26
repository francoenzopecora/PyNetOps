# Phyton_Deployer

hacer un phyton que funcione como un comando, que se le puedan mandar argumentos que sean los archivos de configuracion (.json).

archivos de configuracion (.json)=argumentos.

codigo fuente= objeto.

mapaer N los argumentos un objeto.
como por ej:
mysql -u jbl -p'JBL#2025' -h 149.50.139.238 -P 3306

-u es de usuario
-p es de password (contraseña)
-h es de host
-p es de puerto

La idea del codigo Python es que haga estos 3 pasos.
1.Clonar el repo.
   Permitir el ingreso mediante un link de github.
2.Compilar el proyecto.
   Compilar el Proyecto (.sln).
3.copiar binarios en carptea destino (local-remoto).
   El resultado de la compilacion del proyecto (binarios) permitir almacenarla en una carpta.
   Puede ser:
   * Local:
     Por ej. almancenar los binarios en: C:/Compilados/nombre_proyecto/binarios_proyecto. 
   * Remoto:
     Por ej. almacenar los binarios en:
     
     # 1. Windows → Linux (usando pscp.exe desde CMD o PowerShell)
     pscp -P x C:\Users\Compilados\nombre_proyecto_TMP\binarios_proyecto_TMP USUARIO@HOST:/home/Compilados/nombre_proyecto/binarios_proyecto

     # 2. Windows → Windows (ambos con OpenSSH Server activo)
     pscp -P x C:\Users\Compilados\nombre_proyecto_TMP\binarios_proyecto_TMP USUARIO@HOST:/Users/Compilados/nombre_proyecto/binarios_proyecto

   La idea es permitir al usuario cambiar o ingresar los parametros.
	En -P puse una x pero por defecto es el 22, debria de preguntar si lo envia por ese puerto o si desea cambiarlo.
	Lo mismo con las carptas destino. las de origen seria hacerlas temporales y se borren cuando termino el proceso de traspaso.
 ****
