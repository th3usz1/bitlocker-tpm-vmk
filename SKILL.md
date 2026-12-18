---
name: bitlocker-tpm-vmk
description: >
  Recupera y valida la VMK/FVEK de BitLocker a partir de una captura de analizador
  lógico del bus SPI del TPM (modo solo-TPM). Úsala cuando el usuario tenga una
  captura DSView/DSLogic (.dsl) de un bus SPI/TPM y quiera obtener la clave de
  BitLocker, o pida "analizar la captura DSView", "sniffing del TPM", "recuperar la
  VMK", "TPM2_Unseal", "decodificar SPI del TPM", o identificar el chip SPI/TPM a
  sondar. Trigger: BitLocker, VMK, FVEK, TPM, SPI sniffing, DSLogic, .dsl, DSView,
  dislocker, logic analyzer, TPM2_Unseal. Solo para assessments autorizados sobre
  hardware propio o del cliente.
---

# Recuperación de VMK de BitLocker por sniffing del bus SPI del TPM

Sistematiza, de forma verificable, el análisis completo: tomar una captura cruda del bus
SPI del TPM durante el arranque y llegar a la **VMK** de BitLocker, **validada
criptográficamente** contra los metadatos FVE de una copia forense del disco.

## Contexto y alcance

En BitLocker **modo solo-TPM** (sin PIN/contraseña) el firmware desella la VMK con
`TPM2_Unseal` en cada arranque. En un **TPM discreto (dTPM)** esa respuesta viaja en
claro por un bus físico (SPI/LPC/I²C). Con un analizador lógico pinchando el bus SPI
se captura el arranque y se extrae la VMK offline.

**Esta skill es para evaluaciones de seguridad autorizadas sobre hardware propio o del
cliente.** Todo el trabajo de validación y montaje se hace sobre una **copia forense en
solo lectura**; nunca se reconecta el disco original a su equipo de origen. No cubre
evasión de EDR, C2 ni post-explotación: solo el análisis captura → VMK → FVEK → montaje.

## Qué debe aportar el consultor

- **La captura** `.dsl` de DSView/DSLogic del bus SPI durante el arranque (desde power-on
  hasta el login de Windows). Idealmente con SCK, MISO, MOSI y, si es posible, el CS# del
  TPM. Si solo se capturó el CS# del flash, el pipeline igualmente segmenta por los huecos
  del reloj.
- **Una imagen forense** del volumen BitLocker (p. ej. `ddrescue -f -n /dev/sdX3 vol.img`),
  o al menos los primeros ~1 MiB más el bloque de metadatos FVE, para la validación AES-CCM.
- (Opcional) **Fotos del PCB** si aún hay que identificar el chip a sondar → ver
  `references/chip_identification.md`.

## Prerrequisitos (una vez)

Scripts Python: `numpy` y `cryptography`. Herramienta de montaje: `dislocker`.

```bash
# entorno aislado para los scripts (si el python del sistema no trae las libs)
python3 -m venv ~/.venvs/btlk && ~/.venvs/btlk/bin/pip install -r scripts/requirements.txt
PY=~/.venvs/btlk/bin/python        # usa $PY en lugar de python3 abajo
# dislocker: apt-get install dislocker   (para el paso de montaje)
```

Memoria: el decodificador lee los bits en los flancos **directamente de los bytes
empaquetados** (no desempaqueta el canal entero), así que maneja capturas de miles de
millones de muestras con memoria ~proporcional al tamaño empaquetado (≈ muestras/8).
Ejecuta los scripts con `-I` cuando lean archivos de datos no confiables (`$PY -I scripts/...`).

## Flujo de trabajo

Trabaja en un directorio nuevo y vacío; pasa siempre las rutas de la captura y la imagen
como argumentos.

### 0. (Opcional) Identificar el chip a sondar — desde fotos
Si el consultor envía fotos del PCB, lee `references/chip_identification.md`: ayuda a
reconocer el flash SPI y el TPM (Winbond W25Qxx, Macronix MX25/MX77, Infineon SLB9670,
ST33, Nuvoton NPCT), su encapsulado y pinout, y a elegir los puntos de sondeo.

### 1. Reconocimiento de canales
```bash
$PY scripts/dsl_recon.py captura.dsl
```
Imprime metadatos y, por canal, nivel de reposo y densidad de transiciones, y **propone**
el mapeo SCK/MISO/MOSI/CS#. Confírmalo antes de seguir. Señales típicas: SCK = más
transiciones; las **dos** líneas de datos (MISO/MOSI) = siguientes en transiciones, con
**MOSI reposando más bajo que MISO** (MISO suele —no siempre— reposar alto); CS# = pocas
aserciones. Si en la placa no hay pull-up, ambas líneas de datos reposan bajo: el autodetect
igualmente las distingue por reposo relativo y, si hiciera falta, auto-intercambia MISO/MOSI.

### 2. Decodificar SPI y reconstruir el stream del TPM
```bash
$PY -I scripts/dsl_decode.py captura.dsl -o tpm
# autodetecta canales y orden de bits. Para forzarlos:
#   --sck 3 --miso 1 --mosi 4 --flash-cs 2   [--tpm-cs N si se capturó]
```
Segmenta las transacciones por los huecos del reloj, excluye el tráfico del flash (CS#
flash bajo), decodifica el framing TIS/PTP y concatena las lecturas de `DATA_FIFO`
(`0xD40024`) → `tpm.bin` (stream de respuestas del TPM) y `tpm.conf.npy` (confianza por
bit). Emite un **VEREDICTO**:
- **TPM bus CONFIRMED** (hay registros TIS `0xD4xxxx` + lecturas de FIFO) → sigue al paso 3.
- **NOT a TPM bus** (no hay `0xD4xxxx`) → pinchaste **otro chip SPI** (flash BIOS/EC), no el
  TPM; no hay VMK aquí. En un proyecto con **varios chips sondados**, la captura correcta es
  la que da *CONFIRMED* (ver *identificación del chip correcto* en `methodology.md`).

Si el mapeo MISO/MOSI estaba invertido, el decodificador lo **auto-intercambia** y lo avisa.
Las direcciones top de un bus TPM incluyen `0xd40018` (STS), `0xd40024` (FIFO), `0xd40000`.

### 3. Localizar `TPM2_Unseal` y extraer la VMK
```bash
$PY scripts/tpm_vmk.py tpm.bin --conf tpm.conf.npy --out vmk.bin
```
Busca el framing TPM2 (tag `8001`/`8002`, rc=SUCCESS) y el datum de clave de BitLocker
(invariantes `size=0x2C`, value-type KEY `0x0001`, cipher VMK `0x2003`; el campo `type`
varía entre equipos, p. ej. `2C0000…` o `2C0005…`, por eso se casa con regex, no bytes
exactos) + 32 bytes → `vmk.bin`. Imprime el histograma de **confianza de los 256 bits** de
la VMK (robustez frente al submuestreo). El datum debe aparecer **una sola vez**.

### 4. Validar la VMK (prueba, no conjetura)
```bash
$PY -I scripts/vmk_oracle.py vol.img vmk.bin
```
Lee los metadatos FVE de la imagen, usa la VMK como clave **AES-CCM** para descifrar el
datum de la FVEK y **verifica el MAC** (falsificar un MAC de 128 bits es 2⁻¹²⁸). Si
verifica, la VMK es correcta; revela la **FVEK** y el cipher, que debe **coincidir con el
cipher declarado del volumen** (doble confirmación) → `fvek.bin`.

### 5. (Opcional) Montar el volumen descifrado en solo lectura
```bash
sudo scripts/mount_volume.sh vol.img vmk.bin /mnt/bitlocker
```
Usa `dislocker -r` (solo lectura) sobre la **copia forense**.

### 6. Informe
Redacta un informe con: resumen, cadena de ataque, pasos con
evidencia (stats del decode, framing, firma única, histograma de confianza, oráculo
AES-CCM verificado), hallazgos (VMK/FVEK), impacto y recomendaciones (TPM+PIN, preferir
fTPM, rotar protectores, controles anti-tamper). Trata VMK/FVEK como secretos.

## Resolución de problemas

- **VEREDICTO "NOT a TPM bus" / stream vacío:** o es **otro chip** (flash BIOS/EC — no hay
  VMK; captura equivocada), o el mapeo/orden de bits es erróneo. El decodificador ya
  auto-intercambia MISO/MOSI; si aun así no hay `0xD4xxxx`, corre `dsl_recon.py`, fija
  `--sck/--miso/--mosi/--flash-cs` y prueba `--bitorder little|big`. El orden correcto da un
  reloj regular (espaciados homogéneos). Una flash decodifica como `0x03`+dir de 24 bits
  (direcciones `0x24xxxx`…), nunca `0xD4xxxx`.
- **Dos chips sondados / varias capturas:** decodifica cada una; la del TPM es la que da
  *CONFIRMED*. Si dos dan *CONFIRMED* con VMK distinta, son equipos/volúmenes distintos
  (valida cada una con su imagen en el paso 4).
- **Bits inestables / confianza baja:** captura submuestreada. Usa `--sample integrate`
  (por defecto) que promedia el vecindario de cada bit; si persiste, recaptura con más
  samplerate (≥ 8× el SCK). `--sample edge` toma solo la muestra en el flanco.
- **El firmware lee el FIFO en bloques (payload-len > 1):** el decodificador ya generaliza
  a `size` bytes por transacción (`byte0 = 0x80|(size-1)`); no requiere cambios.
- **Se capturó el CS# del TPM:** pásalo con `--tpm-cs N` para segmentar por CS# (más
  limpio que por huecos del reloj).
- **Varios datums verifican en el oráculo:** es normal (la VMK protege varias claves). El
  script marca la FVEK del volumen (la que coincide con el cipher declarado del dataset FVE).
- **Otros offsets de metadatos:** el oráculo lee los tres offsets tras el GUID (header
  `0xb0`); si una copia está dañada, edita para probar la 2ª/3ª.

## Referencias
- `references/methodology.md` — detalle del formato `.dsl`, framing TIS/PTP sobre SPI,
  estructura de los datums FVE/BitLocker y el oráculo AES-CCM.
- `references/chip_identification.md` — identificación del chip SPI/TPM desde fotos.

## Validación
El pipeline se desarrolló y verificó end-to-end contra un caso de laboratorio propio
(`DSLogic U3Pro16`, 125 MHz, ~4,9 G muestras): reconstruye el stream de respuestas del TPM,
localiza la firma de la VMK **una sola vez**, extrae la VMK con confianza 256/256 bits y la
**valida** con el oráculo AES-CCM (MAC verificado, cipher revelado coincidente con el
declarado del volumen). Las claves recuperadas en ese caso no se incluyen en este repo.
