# Lecturas recomendadas / referencias

Recursos externos de terceros sobre sniffing del TPM, BitLocker y temas afines. Son material
de **contexto**, no un aval; las URLs estaban vigentes al momento de escribir. Esta skill
trabaja sobre capturas crudas `.dsl` de un **DSLogic**; buena parte de las herramientas
públicas usan Saleae, así que se complementan bien.

## Técnica — sniffing del bus del TPM para la VMK de BitLocker
- **Pulse Security — "TPM Sniffing"** (Denis Andzakovic). Artículo de referencia sobre
  interceptar la VMK de BitLocker en el bus del TPM (SPI/LPC) en modo solo-TPM.
  https://pulsesecurity.co.nz/articles/TPM-sniffing
- **"Breaking BitLocker — Bypassing the Windows Disk Encryption"** (vídeo, YouTube).
  Demostración del sniffing de la clave de BitLocker en el bus del TPM durante el arranque.
  https://www.youtube.com/watch?v=wTl4vEednkQ
- **Lucas Teske — "TPM2 BitLocker keys"** (2024). Walkthrough práctico de la captura y
  extracción de la clave desde el TPM.
  https://lucasteske.dev/2024/01/tpm2-bitlocker-keys
- **Wavestone RiskInsight — "BitLocker overview: understanding today's threats"** (2026).
  Panorama de los vectores actuales contra BitLocker, incluido el sniffing del TPM.
  https://www.riskinsight-wavestone.com/en/2026/02/bitlocker-overview-understanding-todays-threats/

## Herramientas
- **ReversecLabs/bitlocker-spi-toolkit**. Decodificador SPI del TPM (orientado a Saleae) y
  extracción de la VMK de BitLocker. Buen contraste del framing TIS/FIFO implementado aquí.
  https://github.com/ReversecLabs/bitlocker-spi-toolkit
- **giggi0x00/Bitlocker-SPI-TPM-Key-sniffing**. Utilidad comunitaria para sniffing de la
  clave de BitLocker por el bus SPI del TPM.
  https://github.com/giggi0x00/Bitlocker-SPI-TPM-Key-sniffing

## Métodos forenses e investigación académica
- **DFRWS — "Forensic method for decrypting TPM-protected BitLocker volumes using Intel DCI"**.
  Método alternativo al sniffing de bus: usa Intel Direct Connect Interface (DCI) para
  descifrar volúmenes BitLocker protegidos por TPM.
  https://dfrws.org/wp-content/uploads/2023/03/Forensic_method_for_decrypting_TPM-protected_BitLocker_volumes_using_Intel_DCI.pdf
- **Schmitz, N. (Hochschule Luzern) — "BitLocker Under Attack: TPM Sniffing and
  Countermeasures"** (tesis, 2025/2026). PoC de extracción de la VMK sobre TPM discreto y
  análisis de contramedidas (pre-boot PIN, Secure Boot, anti-tamper). DOI 10.5281/zenodo.23191421.
  https://zenodo.org/records/23191421
- **Forensic Science International: Digital Investigation** — artículo, pii
  `S2666-2817(23)00015-X`. La página del editor no permite fetch automatizado (HTTP 403);
  verifica título/DOI al abrirla.
  https://www.sciencedirect.com/science/article/pii/S266628172300015X

## Técnica relacionada (más allá de BitLocker)
- **Bureau Veritas — "Ataques de TPM sniffing contra objetivos que no son BitLocker"** (ES).
  El mismo tipo de ataque aplicado a otros secretos que cruzan el bus del TPM.
  https://cybersecurity.bureauveritas.com/es/blog/ataques-de-tpm-sniffing-contra-objetivos-que-no-son-bitlocker
- **Cyloq — CVE-2026-0714: "TPM sniffing LUKS keys on an embedded device"**. Misma clase de
  ataque (sniffing del bus del TPM) aplicada a claves de LUKS en un dispositivo embebido.
  https://www.cyloq.se/research/cve-2026-0714-tpm-sniffing-luks-keys-on-an-embedded-device

---
> Nota: el enlace original de ScienceDirect que circuló era una URL **firmada temporal de
> AWS** (incluía credenciales `X-Amz-*` en el query string). No la publiques ni la guardes:
> caduca y expone un token. Usa siempre la URL canónica `.../pii/...` de arriba.
