# bitlocker-tpm-vmk

**Skill de Claude Code para recuperar y validar la VMK/FVEK de BitLocker a partir de una
captura de analizador lógico del bus SPI del TPM** (BitLocker en modo *solo-TPM*, TPM
discreto). Sistematiza, de forma reproducible, el análisis captura → VMK → FVEK → montaje,
con validación criptográfica.

> ⚠️ **Uso autorizado únicamente.** Esta herramienta es para evaluaciones de seguridad sobre
> **hardware propio o con autorización explícita del propietario** (pentesting, red team,
> investigación, recuperación forense de datos propios). Requiere **acceso físico** al equipo.
> Tú eres responsable del uso que le des. No incluye evasión de EDR, C2 ni post-explotación:
> solo el análisis de la captura y la validación de la clave.

---

## 🧠 Contexto

En **BitLocker modo solo-TPM** (sin PIN ni contraseña) el firmware desella la VMK (*Volume
Master Key*) con el comando `TPM2_Unseal` en **cada arranque**, sin interacción del usuario.
Si el equipo usa un **TPM discreto (dTPM)**, esa respuesta viaja **en claro** por un bus
físico (SPI/LPC/I²C). Con un analizador lógico pinchando el bus SPI durante el arranque se
captura ese tráfico y se extrae la VMK **offline**.

Esta skill toma la captura cruda (`.dsl` de DSView/DSLogic) y:

1. Identifica las señales SPI (SCK/MISO/MOSI/CS#) y el orden de bits.
2. Decodifica el SPI y reconstruye el flujo de respuestas del TPM (framing TIS/PTP → FIFO).
3. Localiza el `TPM2_Unseal` y extrae la **VMK** de 256 bits.
4. **Valida** la VMK con un oráculo **AES-CCM** contra los metadatos FVE de una copia forense
   (si el MAC verifica, la clave es correcta: falsificarlo es 2⁻¹²⁸), y revela la **FVEK**.
5. (Opcional) monta el volumen descifrado en **solo lectura** con `dislocker`.

Mitigaciones que confirma un informe de esta skill: añadir **TPM+PIN**, preferir **fTPM**
(dentro del SoC, sin bus externo), rotar los protectores de BitLocker y controles anti-tamper.
Ver [`docs/CONTEXT.md`](docs/CONTEXT.md) para el trasfondo y [`docs/REFERENCES.md`](docs/REFERENCES.md)
para lecturas recomendadas (Pulse Security, ReversecLabs, DFRWS/Intel DCI, etc.).

---

## 📦 Requisitos

- **Python 3.9+** con `numpy` y `cryptography` (ver [`scripts/requirements.txt`](scripts/requirements.txt)).
- **`dislocker`** para el paso opcional de montaje (`apt-get install dislocker`).
- Para capturar: un **analizador lógico** (p. ej. DSLogic U3Pro16) y **DSView**.
- **RAM**: el decodificador carga un canal desempaquetado en memoria (~1 byte/muestra); para
  capturas de ~5 G muestras conviene tener **~6–8 GB libres**.

---

## 🚀 Instalación / importar en Claude Code

Las skills personales de Claude Code viven en `~/.claude/skills/<nombre>/`.

### Opción A — clonar directo en la carpeta de skills (recomendado)
```bash
git clone https://github.com/<tu-usuario>/bitlocker-tpm-vmk ~/.claude/skills/bitlocker-tpm-vmk
cd ~/.claude/skills/bitlocker-tpm-vmk
./install.sh          # crea el venv con numpy + cryptography
```

### Opción B — clonar donde quieras y enlazar
```bash
git clone https://github.com/<tu-usuario>/bitlocker-tpm-vmk
cd bitlocker-tpm-vmk
./install.sh --link   # crea el venv y enlaza la skill en ~/.claude/skills/
```

Reinicia Claude Code (o empieza una sesión nueva) y la skill quedará disponible: se activa
sola cuando menciones una captura `.dsl`/DSView de un bus SPI/TPM y pidas recuperar la VMK,
o puedes invocarla por su nombre. Verifica con `/skills` o pidiéndole a Claude que la liste.

---

## 🛠️ Uso

Necesitas aportar:
- **La captura `.dsl`** del bus SPI del TPM durante el arranque (power-on → login).
- **Una imagen forense** del volumen BitLocker (`ddrescue -f -n /dev/sdX3 vol.img`) para la
  validación AES-CCM y el montaje.
- (Opcional) **fotos del PCB** si aún hay que identificar el chip a sondar.

### Vía Claude Code (recomendado)
Abre Claude Code en un directorio de trabajo y pide algo como:

> «Tengo una captura DSView del bus SPI del TPM en `captura.dsl` y una imagen forense en
> `vol.img`. Recupera la VMK de BitLocker y valídala.»

Claude seguirá el flujo de la skill (recon → decode → VMK → validación → montaje) y te irá
mostrando la evidencia. Más ejemplos en [`docs/PROMPTS.md`](docs/PROMPTS.md).

### Vía CLI (manual, paso a paso)
Usa el intérprete del venv (`install.sh` lo deja en `~/.venvs/btlk`):
```bash
PY=~/.venvs/btlk/bin/python
S=~/.claude/skills/bitlocker-tpm-vmk/scripts

# 1) Reconocer canales (confirma el mapeo SCK/MISO/MOSI/CS)
$PY -I "$S/dsl_recon.py" captura.dsl

# 2) Decodificar SPI y reconstruir el stream del TPM
$PY -I "$S/dsl_decode.py" captura.dsl -o tpm
#   autodetecta canales y orden de bits; para forzar:
#   --sck 3 --miso 1 --mosi 4 --flash-cs 2   [--tpm-cs N si se capturó]

# 3) Localizar TPM2_Unseal y extraer la VMK (+ confianza por bit)
$PY "$S/tpm_vmk.py" tpm.bin --conf tpm.conf.npy --out vmk.bin

# 4) Validar la VMK contra los metadatos FVE (oráculo AES-CCM) → revela la FVEK
$PY -I "$S/vmk_oracle.py" vol.img vmk.bin

# 5) (Opcional) montar el volumen descifrado en solo lectura
sudo "$S/mount_volume.sh" vol.img vmk.bin /mnt/bitlocker
```

**Comprobación rápida (paso 2):** las direcciones top deben incluir `0xd40018` (STS),
`0xd40024` (FIFO) y `0xd40000` (ACCESS). Si no, revisa el mapeo de canales u orden de bits
(ver *Resolución de problemas* en [`SKILL.md`](SKILL.md)).

---

## 📁 Estructura del repo
```
bitlocker-tpm-vmk/
├── SKILL.md                     # instrucciones que carga Claude Code (flujo + troubleshooting)
├── README.md                    # este archivo
├── install.sh                   # crea el venv (y opcionalmente enlaza la skill)
├── LICENSE
├── scripts/
│   ├── dsl_recon.py             # 1) identifica canales SCK/MISO/MOSI/CS y orden de bits
│   ├── dsl_decode.py            # 2) SPI → reconstruye el stream de respuestas del TPM
│   ├── tpm_vmk.py               # 3) framing TPM2 + TPM2_Unseal + extrae la VMK + confianza
│   ├── vmk_oracle.py            # 4) valida la VMK (AES-CCM vs metadatos FVE) → FVEK
│   ├── mount_volume.sh          # 5) monta el volumen descifrado en solo lectura (dislocker)
│   └── requirements.txt
├── references/
│   ├── methodology.md           # formato .dsl, framing TIS/PTP, datums FVE, oráculo AES-CCM
│   └── chip_identification.md   # identificar el chip SPI/TPM desde fotos del PCB
└── docs/
    ├── CONTEXT.md               # trasfondo de la técnica y referencias públicas
    ├── REFERENCES.md            # lecturas recomendadas (blogs, herramientas, papers)
    └── PROMPTS.md               # prompts de ejemplo para usar la skill
```

---

## 🔒 Manejo de claves y datos
La VMK y la FVEK **descifran el volumen completo**: trátalas como secretos (almacénalas
cifradas, bórralas cuando no se necesiten). El `.gitignore` de este repo excluye capturas
(`*.dsl`), imágenes (`*.img`), claves (`*.bin`) y salidas intermedias para que **nunca** se
suban por accidente.

## 📄 Licencia
MIT — ver [`LICENSE`](LICENSE).
