"""Driver del nRF905 -- SPI (bus 3, chip select 0) + control de pines,
para la Orange Pi 4 Pro. Configurado a 915MHz. Pensado para probar
transmisor y receptor entre dos placas (o una placa en cada extremo del
equipo, ej. esta y la de un compa en su Raspberry Pi -- ahi solo cambia
el mapeo de pines, no los valores del registro RF."""
import time
import gpiod
import spidev

SPI_BUS, SPI_CS = 3, 0
SPI_SPEED_HZ = 1_000_000

# gpiochip + offset reales de cada pin de control -- confirmados con
# `gpio readall` + el device tree, no los nombres "PKx"/"PLx" del
# diagrama del fabricante (esos no siempre cuadran con el chip real,
# ver el chat/README para el porque).
PWR_UP = ("gpiochip1", 12)   # pin fisico 13
TRX_CE = ("gpiochip0", 329)  # pin fisico 15
TX_EN = ("gpiochip1", 2)     # pin fisico 18
DR = ("gpiochip0", 119)      # pin fisico 22
AM = ("gpiochip0", 96)       # pin fisico 29
CD = ("gpiochip0", 97)       # pin fisico 31

# Comandos SPI (datasheet nRF905 seccion 9.2) -- todos "desde byte 0".
WC, RC = 0x00, 0x10
WTP, RTP = 0x20, 0x21
WTA, RTA = 0x22, 0x23
RRP = 0x24

# RF-config para 915MHz exactos: fRF = (422.4 + CH_NO/10) * (1+HFREQ_PLL)
#   CH_NO=351, HFREQ_PLL=1 -> (422.4+35.1)*2 = 915.0MHz
# Todo lo demas se deja en su default del datasheet (potencia +6dBm,
# direcciones/payload de 4 bytes, CRC de 16 bits, cristal de 16MHz --
# coincide con el que trae la placa). La direccion default E7E7E7E7 se
# usa igual en ambos extremos para esta prueba simple punto a punto.
RF_CONFIG = bytes([
    0x5F,  # byte0: CH_NO[7:0]
    0x0F,  # byte1: CH_NO[8]=1, HFREQ_PLL=1, PA_PWR=11(+10dBm), resto en 0
    0x44,  # byte2: TX_AFW=4, RX_AFW=4 (default)
    0x10,  # byte3: RX_PW=16 (igual que el compa)
    0x10,  # byte4: TX_PW=16 (igual que el compa)
    0xE7, 0xE7, 0xE7, 0xE7,  # bytes5-8: RX_ADDRESS (default)
    0xDF,  # byte9: CRC16, XOF=16MHz (011, NO el 100=20MHz del default), UP_CLK
])
DEFAULT_ADDRESS = bytes([0xE7, 0xE7, 0xE7, 0xE7])
PAYLOAD_LEN = 16  # debe coincidir con RX_PW/TX_PW de arriba y con el payload del compa


class NRF905:
    def __init__(self):
        self._lines = {}
        for name, (chip, off) in (("pwr_up", PWR_UP), ("trx_ce", TRX_CE), ("tx_en", TX_EN)):
            line = gpiod.Chip(chip).get_line(off)
            line.request(consumer="nrf905", type=gpiod.LINE_REQ_DIR_OUT, default_val=0)
            self._lines[name] = line
        for name, (chip, off) in (("dr", DR), ("am", AM), ("cd", CD)):
            line = gpiod.Chip(chip).get_line(off)
            line.request(consumer="nrf905", type=gpiod.LINE_REQ_DIR_IN)
            self._lines[name] = line

        self.spi = spidev.SpiDev()
        self.spi.open(SPI_BUS, SPI_CS)
        self.spi.mode = 0
        self.spi.max_speed_hz = SPI_SPEED_HZ

        # Config se escribe en power-down (PWR_UP=0) -- funciona en
        # cualquier modo de ahorro de energia segun el datasheet.
        self._lines["pwr_up"].set_value(0)
        self._lines["trx_ce"].set_value(0)
        self.spi.xfer2([WC] + list(RF_CONFIG))

    def close(self):
        self._lines["pwr_up"].set_value(0)
        self._lines["trx_ce"].set_value(0)
        self.spi.close()
        for line in self._lines.values():
            line.release()

    def send(self, payload, address=DEFAULT_ADDRESS):
        if len(payload) > PAYLOAD_LEN:
            raise ValueError(f"payload maximo {PAYLOAD_LEN} bytes")
        payload = bytes(payload) + bytes(PAYLOAD_LEN - len(payload))

        self._lines["trx_ce"].set_value(0)
        self._lines["tx_en"].set_value(1)
        self._lines["pwr_up"].set_value(1)
        time.sleep(0.003)  # PWR_DWN -> STBY, max 3ms (tabla 21)

        self.spi.xfer2([WTA] + list(address))
        self.spi.xfer2([WTP] + list(payload))

        self._lines["trx_ce"].set_value(1)
        time.sleep(0.015)  # STBY->TX + tiempo de aire del paquete, con margen
        self._lines["trx_ce"].set_value(0)
        self._lines["pwr_up"].set_value(0)

    def receive(self, timeout=5.0):
        self._lines["tx_en"].set_value(0)
        self._lines["pwr_up"].set_value(1)
        time.sleep(0.003)
        self._lines["trx_ce"].set_value(1)

        start = time.monotonic()
        try:
            while time.monotonic() - start < timeout:
                if self._lines["dr"].get_value():
                    rx = self.spi.xfer2([RRP] + [0] * PAYLOAD_LEN)
                    return bytes(rx[1:])
                time.sleep(0.01)
            return None
        finally:
            self._lines["trx_ce"].set_value(0)
            self._lines["pwr_up"].set_value(0)
