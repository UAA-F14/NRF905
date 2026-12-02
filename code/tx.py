"""Transmisor de prueba: manda un mensaje con numero de secuencia cada
2 segundos. Correr con sudo (SPI + GPIO)."""
import time
from nrf905 import NRF905

radio = NRF905()
try:
    n = 0
    while True:
        msg = f"hola {n}".encode()
        radio.send(msg)
        print(f"mandado: {msg!r}")
        n += 1
        time.sleep(2)
except KeyboardInterrupt:
    pass
finally:
    radio.close()
