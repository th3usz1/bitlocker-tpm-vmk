# Metodología y formatos — VMK de BitLocker por SPI del TPM

Referencia técnica para adaptar el pipeline cuando una captura nueva difiere del caso base.

## 1. Formato del archivo `.dsl` (DSView / DSLogic)

Es un **ZIP** con:
- `header` — INI: `samplerate`, `total samples`, `total probes`, `total blocks`, `probeN`.
- `session` — JSON con la configuración (canales habilitados, umbral, etc.).
- `decoders` — decodificadores guardados (normalmente vacío).
- `L-<ch>/<n>` — **datos por canal**: para cada canal habilitado, sus muestras empaquetadas
  en bloques de 2 MiB. **1 bit por muestra, 8 muestras por byte, LSB = muestra más temprana**
  (orden de bits `little`). Concatenar los bloques `L-<ch>/0..N` de un canal y
  `np.unpackbits(..., bitorder="little")` da el tren de muestras de ese canal.

El muestreo es por **tiempo absoluto**: todos los canales comparten el mismo reloj de
muestreo (`samplerate`); el índice de muestra es común a todos.

## 2. Identificación de canales

Por nivel de reposo (media de bits) y densidad de transiciones:
- **SCK** (reloj): la mayor densidad de transiciones.
- **MISO / MOSI**: las **dos** líneas con más transiciones tras SCK (datos). MISO lleva la
  VMK (TPM→CPU); MOSI lleva comandos/direcciones (CPU→TPM).
- **CS#** (flash y/o TPM): pocas transiciones. El del flash sirve para **excluir** el
  tráfico del flash SPI que comparte el bus; el del TPM, si se capturó, delimita exacto.

**MISO no siempre reposa alto.** Lo habitual es MISO reposo **alto** (pull-up) y MOSI
**bajo**, pero hay placas sin pull-up donde **ambas** líneas de datos reposan bajo. No
distingas MISO/MOSI solo por "reposo alto": usa que **MOSI reposa más bajo que MISO** entre
las dos líneas de datos (heurística que cubre ambos casos). El autodetect del decodificador
lo hace así; si aun así falla, **auto-intercambia MISO↔MOSI** y se queda con el mapeo que
produzca registros TIS. Fuerza con `--miso/--mosi` si quieres fijarlo.

Orden de bits: el correcto produce un **reloj regular** (espaciados de flanco homogéneos).
`little` es lo normal en DSView.

### Identificación del chip correcto (dos chips sondados)
En un assessment real se suele pinchar **más de un chip SPI** de la placa para dar con el
TPM. El decodificador emite un **VEREDICTO** por captura según la presencia de registros TIS
(`0xD4xxxx`) y lecturas de `DATA_FIFO`:
- **TPM bus CONFIRMED** — hay registros TIS y FIFO: aquí puede estar la VMK → `tpm_vmk.py`.
- **NOT a TPM bus** — no hay `0xD4xxxx`: es **otro dispositivo SPI** (típicamente la flash
  BIOS/EC). No hay VMK por mucho que se decodifique; se descarta.

Así, con varias capturas del mismo proyecto, la **correcta es la que da el veredicto
CONFIRMED**. Una flash decodifica como lecturas `0x03`+dirección de 24 bits (direcciones
tipo `0x24xxxx`, nunca `0xD4xxxx`): señal inequívoca de que **no** es el TPM. Si dos capturas
dan CONFIRMED con **VMK distinta**, son **volúmenes/equipos distintos** (cada VMK es correcta
para el suyo) o estados distintos; solo el oráculo AES-CCM (§7) desempata.

## 3. SPI y muestreo

El TPM (TCG PTP) usa **SPI modo 0** (datos válidos en el flanco de subida de SCK). Se
muestrean MISO/MOSI **en el flanco de subida**. Con pocos samples por bit (p. ej. 4× a
125 MHz sobre SCK de 32 MHz) el muestreo puntual puede capturar transiciones: usar
integración/vecindario por bit (promedio alrededor del flanco) y una **confianza por bit**
= acuerdo del vecindario. Conviene muestrear a ≥ 8× la frecuencia de SCK.

El flash y el TPM pueden correr a **distintas** frecuencias de SCK en la misma captura; no
asumas un periodo de bit global para el muestreo — agrupa 8 flancos = 1 byte (robusto a la
frecuencia) y usa un offset de muestreo **local**.

**Capturas grandes (memoria).** A 250 MHz una captura de decenas de segundos son **miles de
millones de muestras** (p. ej. 15.4 G ≈ 15 GB/canal si se desempaqueta entero). El
decodificador **no** desempaqueta el canal completo: detecta flancos de SCK por bloques y
lee los bits en los índices de flanco **directamente de los bytes empaquetados** (gather),
manteniendo la memoria en ~O(tamaño empaquetado) sea cual sea la duración.

## 4. Framing TIS/PTP sobre SPI

Cada transacción (CS# del dispositivo asertado):
- **byte 0** (MOSI): `bit7` = R/W (1=read, 0=write); `bits[5:0]` = `size-1` (1..64 bytes).
- **bytes 1–3** (MOSI): dirección de registro de 24 bits, **big-endian**, en el espacio
  TIS `0xD4xxxx` para la localidad 0. Registros clave:
  - `0xD40000` ACCESS · `0xD40018` STS · `0xD40024` **DATA_FIFO** · `0xD40014` DID/VID.
- **wait states**: tras la cabecera, el TPM inserta esperas por control de flujo
  conduciendo MISO; los bytes de espera se descartan.
- **datos**: `size` bytes. En lectura viajan por MISO; en escritura por MOSI.

Si **no** se capturó el CS# del TPM, se segmenta por **huecos de inactividad del reloj**
(p. ej. > 200 ns, o ~4× el periodo de bit local) y se excluyen las transacciones donde el
CS# del flash está bajo.

**Reconstrucción de la respuesta del TPM**: concatenar, en orden temporal, los `size` bytes
de datos de cada **lectura de `DATA_FIFO`** (`byte0 = 0x80|(size-1)`, dir `0xD40024`). En
el caso de referencia el firmware leía el FIFO **byte a byte** (una lectura de 1 byte por
transacción); el decodificador también soporta lecturas de varios bytes.

## 5. Framing de respuesta TPM2

En el stream reconstruido, cada respuesta TPM2: `tag`(2) `responseSize`(4) `responseCode`(4),
big-endian. `tag`=`0x8001` (sin sesión) u `0x8002` (con sesión de autorización);
`responseCode`=0 = SUCCESS. El `TPM2_Unseal` que entrega la VMK aparece como respuesta con
sesión (`0x8002`). Recorrer el stream saltando `responseSize` confirma que el framing es
coherente (decodificación correcta).

## 6. Datum de clave de BitLocker (la VMK en claro)

Dentro de la respuesta desellada, la VMK va como **key datum**:
```
2C 00 00 00 | 01 00 00 00 | 03 20 00 00 | <32 bytes AES-256>
 size=0x002C   value-type    cipher 0x2003(VMK)   clave
```
Buscar la cabecera y tomar los 32 bytes siguientes como VMK. Debe haber **exactamente una**
coincidencia en todo el arranque.

**El campo `type` varía entre equipos.** Son invariantes `size=0x002C`,
`value-type=0x0001` (KEY) y `cipher=0x2003` (VMK); el `type` (3er/4º byte) y los reservados
cambian (se han visto `2C000000…` y `2C000500…`). No busques los 12 bytes exactos: casa solo
los invariantes con la regex `2c00[0-9a-f]{4}0100[0-9a-f]{4}0320[0-9a-f]{4}([0-9a-f]{64})`
(lo que hace `tpm_vmk.py`). Buscar la firma exacta falla en equipos con `type≠0`.

## 7. Metadatos FVE y oráculo AES-CCM (validación)

En el **volumen** BitLocker (offset 0 de la imagen forense):
- Cabecera: firma `-FVE-FS-` en offset 3.
- **Tres offsets** de bloques de metadatos (uint64 LE) tras el GUID, en header **`0xb0`**.

En el bloque de metadatos:
- Info BITLOCKER (`-FVE-FS-`) y, en `+0x40`, la **cabecera del dataset**:
  `size`(4) `version`(4=1) `header_size`(4=0x30) `copy_size`(4) `GUID`(16) `counter`(4)
  **`algorithm`(2)** … El campo `algorithm` (en dataset+0x24) es el **cipher del volumen**
  (p. ej. `0x8004` = AES-XTS-128).
- **Datums AES-CCM** (value-type `0x0005`): `header`(8) `nonce`(12) `MAC`(16) `payload`.
  La VMK descifra el datum de la FVEK.

**Oráculo**: `AESCCM(vmk, 16).decrypt(nonce, payload || MAC, None)`. Si no lanza
`InvalidTag`, el MAC verifica → VMK probada (2⁻¹²⁸). El plaintext es otro key datum:
`...[cipher u16 en +8][key en +12]`. La **FVEK del volumen** es el datum cuyo `cipher`
coincide con el `algorithm` declarado del dataset. (Varios datums pueden verificar porque
la VMK protege varias claves; elegir por el cipher declarado.)

Ciphers: `0x2003` VMK · `0x8004` AES-XTS-128 · `0x8005` AES-XTS-256 · `0x2000/0x2001`
AES-CBC 128/256 · `0x1000/0x1001` AES-CBC+diffuser.

## 8. Acceso al volumen
`dislocker -V <img> -K <vmk.bin> -r -- <dir>` monta un `dislocker-file` descifrado; montarlo
`-o ro,loop`. Siempre sobre la **copia forense**. `dislocker-metadata -V <img>` sirve de
contraste de los metadatos parseados a mano.
