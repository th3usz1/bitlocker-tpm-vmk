# Prompts de ejemplo

La skill se activa sola cuando tu mensaje menciona una captura `.dsl`/DSView de un bus
SPI/TPM y el objetivo de recuperar la clave de BitLocker. También puedes invocarla por su
nombre. Aquí tienes prompts listos para copiar.

## Flujo completo (lo más habitual)
```
Tengo una captura DSView del bus SPI del TPM en `captura.dsl` y una imagen forense del
volumen BitLocker en `vol.img`. Recupera la VMK de BitLocker y valídala contra los
metadatos FVE. Trabaja en este directorio y muéstrame la evidencia de cada paso.
```

## Paso 0 — Identificar el chip a sondar (desde fotos)
Adjunta las fotos del PCB en el mensaje:
```
Te paso fotos de la placa de un equipo que voy a evaluar (con autorización). Ayúdame a
identificar el chip de flash SPI y el TPM, decirme si es TPM discreto o fTPM, y qué pines
(SCK/MISO/MOSI/CS#/GND) debo pinchar para capturar el bus del TPM.
```

## Solo reconocimiento de canales
```
Antes de decodificar, corre el reconocimiento sobre `captura.dsl` y dime el mapeo de
canales (SCK/MISO/MOSI/CS#) y el orden de bits que detectas.
```

## Decodificar y extraer la VMK (sin montar)
```
Decodifica `captura.dsl`, reconstruye el stream del TPM, localiza el TPM2_Unseal y extrae
la VMK. Dame la VMK en hex y el histograma de confianza por bit. Todavía no montes nada.
```

## Forzar el mapeo si el autodetect falla
```
El decode salió con direcciones raras. Vuelve a decodificar `captura.dsl` forzando
SCK=3, MISO=1, MOSI=4, flash-CS=2, y prueba bitorder little y big. Objetivo: que las
direcciones top incluyan 0xd40018, 0xd40024 y 0xd40000.
```

## Validar una VMK que ya tengo
```
Ya tengo una VMK en `vmk.bin`. Valídala contra `vol.img` con el oráculo AES-CCM y dime si
el MAC verifica, la FVEK revelada y el cipher del volumen.
```

## Montar el volumen (solo lectura)
```
La VMK está validada. Monta el volumen de `vol.img` en solo lectura con dislocker en
/mnt/bitlocker y lístame el contenido raíz. No escribas nada en la imagen.
```

## Redactar el informe
```
Con los resultados de este caso, redáctame un informe técnico: resumen ejecutivo, cadena
de ataque, pasos con su evidencia (stats del decode, framing TPM2, firma única de la VMK,
histograma de confianza, oráculo AES-CCM), hallazgos (VMK/FVEK), impacto y recomendaciones.
Trata las claves como material sensible.
```

---

## Referencia rápida de CLI
Equivalente manual, usando el venv de `install.sh`:
```bash
PY=~/.venvs/btlk/bin/python
S=~/.claude/skills/bitlocker-tpm-vmk/scripts

$PY -I "$S/dsl_recon.py"  captura.dsl
$PY -I "$S/dsl_decode.py" captura.dsl -o tpm
$PY     "$S/tpm_vmk.py"   tpm.bin --conf tpm.conf.npy --out vmk.bin
$PY -I  "$S/vmk_oracle.py" vol.img vmk.bin
sudo    "$S/mount_volume.sh" vol.img vmk.bin /mnt/bitlocker
```
