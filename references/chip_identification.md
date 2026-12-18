# Identificación del chip SPI/TPM a sondar (desde fotos del PCB)

Módulo opcional del paso 0. El consultor envía fotos del PCB; el objetivo es localizar
**dónde** pinchar el bus por el que viaja el tráfico del TPM. Esto es identificación de
componentes (leer serigrafía y encapsulado), no intrusivo.

## Cómo pedir y leer las fotos
Pide: (1) vista general de la placa, (2) **macros nítidas y bien iluminadas** de los chips
candidatos y su serigrafía, (3) la zona cercana a cualquier módulo anti-tamper/TPM. Lee el
**part number** impreso en cada chip y su marca. Si no hay esquemático (lo normal), se
razona por marcas + encapsulado + proximidad.

## Dos arquitecturas posibles
- **dTPM discreto**: chip TPM propio con su bus (SPI/LPC/I²C). El tráfico `TPM2_Unseal`
  cruza **su** bus → ahí se pincha. Es el caso vulnerable al sniffing.
- **fTPM (firmware TPM)**: el TPM vive dentro del SoC/CPU (p. ej. AMD PSP) y **no** expone
  un bus externo → no hay dónde pinchar (mitigación). Si no aparece un TPM discreto ni un
  bus de TPM accesible, sospecha fTPM y dilo.

El TPM discreto a veces **comparte** el bus SPI con el chip de **flash SPI** (BIOS). En ese
caso se sondea el bus SPI del flash y se filtra por CS#: el tráfico del TPM aparece cuando
el CS# del flash está **deasertado** (ver methodology.md).

## Marcas y part numbers típicos

**TPM discretos (SPI/LPC/I²C):**
- Infineon **SLB9670** (SPI), SLB9665/9660 (LPC) — serigrafía "Infineon" + código.
- STMicro **ST33** (ST33TPHF2xSPI, SPI).
- Nuvoton **NPCT6xx** / **NPCT7xx** (rTPM, SPI).
- Encapsulados frecuentes: TSSOP-28, VQFN-32, TSSOP-20.

**Flash SPI NOR (BIOS/boot, comparten bus):**
- **Winbond W25Qxx** (p. ej. W25Q128, W25Q256) — serigrafía "winbond 25Qxxx".
- **Macronix MX25Lxxx / MX25Uxxx / MX77Uxxx** (p. ej. MX25U25673G, MX77U25650F).
- GigaDevice **GD25**, ISSI **IS25**, Micron/ST **N25Q/M25P**.
- Encapsulados: **SOP-8 150mil** (pequeño) o **SOP-8 200mil** (ancho); también WSON-8.

## Pinout SOP-8 de un flash SPI NOR (estándar, para enganchar la pinza)
```
        ┌───────┐
 CS#  1 │●      │ 8  VCC
 SO/  2 │       │ 7  HOLD#/IO3
 MISO   │       │
 WP#/ 3 │       │ 6  SCLK
 IO2    │       │
 GND  4 │       │ 5  SI/MOSI
        └───────┘
```
- **1 CS#**, **2 SO (MISO)**, **5 SI (MOSI)**, **6 SCLK**, **4 GND**, **8 VCC**,
  3 WP#/IO2, 7 HOLD#/IO3. (En modo quad, IO2/IO3 también llevan datos.)
- Para sniffing SPI en modo single basta con **SCK, MISO, MOSI, GND** y, si se puede, el
  **CS#** del dispositivo objetivo. Captura MISO sí o sí (por ahí sale la VMK).

Un TPM SPI discreto no sigue el pinout del flash: usa su **datasheet** (SLB9670/ST33/NPCT)
para localizar SPI_CLK, SPI_MISO, SPI_MOSI, SPI_CS# y GND.

## Puntos de sondeo y captura
- Engancha una **pinza SOIC-8** en el flash, o microsonda en los pads/vías del bus del TPM.
- Comparte **GND** con el analizador. Ajusta el umbral lógico a la tensión del bus (1.8 V o
  3.3 V — compruébalo antes).
- Muestrea a **≥ 8×** la frecuencia de SCK (SCK suele ser 16–50 MHz → 125+ MHz de muestreo).
- Captura **desde power-on hasta el login** de Windows (el unseal ocurre temprano en el boot).
- Verifica señales vivas antes de la toma larga: SCK con reloj, MISO/MOSI con datos, CS#
  asertándose.

## Salida de este paso
Qué chip(s) sondar, qué pin es cada señal, tensión del bus, y si se trata de dTPM (sondéable)
o probable fTPM (no sondéable). Con eso, el consultor captura y se pasa al paso 1 (recon).
