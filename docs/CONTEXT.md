# Contexto de la técnica

## El problema: BitLocker en modo solo-TPM
BitLocker cifra el volumen con la **FVEK** (*Full Volume Encryption Key*), que a su vez está
protegida por la **VMK** (*Volume Master Key*). La VMK se guarda cifrada por uno o varios
**protectores**: contraseña de recuperación, TPM, TPM+PIN, clave USB, etc.

En **modo solo-TPM** (la configuración por defecto en muchos despliegues, pensada para que el
equipo arranque sin que el usuario teclee nada), el único protector es el TPM. En cada
arranque, el gestor de arranque pide al TPM que **deselle** la VMK con `TPM2_Unseal`,
condicionado a que los registros **PCR** (medidas del firmware/boot) estén en el estado
esperado. Si coinciden, el TPM entrega la VMK **sin ninguna interacción del usuario**.

## Por qué es sniffeable (TPM discreto)
Un **TPM discreto (dTPM)** es un chip aparte en la placa, conectado a la CPU por un bus
serie: **SPI**, **LPC** o **I²C**. La respuesta de `TPM2_Unseal` —que contiene la VMK en
claro— cruza ese bus físico. Con acceso físico al PCB y un **analizador lógico** barato
pinchando el bus, se captura el arranque y se extrae la VMK offline. No se rompe ninguna
primitiva criptográfica: la clave simplemente **viaja en claro** por un cable accesible.

La causa raíz es que en modo solo-TPM **no hay secreto del usuario** en el arranque, así que
no hay nada que impida reproducir y capturar el desellado.

## Qué lo mitiga
- **TPM + PIN (o + contraseña):** sin el PIN el TPM no desella la VMK → no hay nada que
  capturar en el bus. Es la mitigación directa y prioritaria.
- **fTPM (firmware TPM):** el TPM vive dentro del SoC/CPU (p. ej. AMD PSP, Intel PTT) y **no
  expone un bus externo** donde pinchar. Preferible frente a un dTPM.
- **Rotar los protectores** tras una exposición (suspender/reactivar BitLocker o re-cifrar).
- **Controles físicos / anti-tamper:** sellos, detección de apertura, custodia del equipo.

## Alcance de esta skill
Cubre **solo** la cadena de análisis: captura del bus → decodificación SPI → reconstrucción
del flujo del TPM → `TPM2_Unseal` → VMK → validación AES-CCM contra los metadatos FVE →
(opcional) montaje en solo lectura de una **copia forense**. No incluye ni pretende incluir
evasión de defensas, comando y control, ni acciones de post-explotación.

## Referencias públicas (conceptos y herramientas)
- **TCG PC Client Platform TPM Profile (PTP)** — define el framing TIS/FIFO sobre SPI/LPC.
- **TCG TPM 2.0 Library** — estructura de comandos/respuestas (`TPM2_Unseal`, tags, rc).
- Demostraciones públicas de *TPM sniffing* para extraer la VMK de BitLocker en modo
  solo-TPM sobre TPM discretos (comunidad de hardware hacking / seguridad ofensiva).
- **`dislocker`** (Romain Coltel) — parseo de metadatos FVE y descifrado de volúmenes
  BitLocker; útil como contraste del oráculo implementado aquí.
- Guías de **Microsoft** sobre protectores de BitLocker que recomiendan TPM+PIN para
  escenarios con riesgo de acceso físico.

Esta técnica es conocida y está documentada públicamente; aquí se empaqueta de forma
reproducible para evaluaciones **autorizadas** y recuperación forense de datos **propios**.

Una lista curada de blogs, herramientas y papers (Pulse Security, ReversecLabs
bitlocker-spi-toolkit, Lucas Teske, DFRWS/Intel DCI, tesis HSLU, CVE-2026-0714 sobre LUKS,
etc.) está en [`REFERENCES.md`](REFERENCES.md).
