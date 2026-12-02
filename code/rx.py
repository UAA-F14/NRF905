"""Receptor de prueba: se queda escuchando y muestra cada paquete que
llegue (quitando los bytes de relleno en 0 al final). Correr con sudo."""
from nrf905 import NRF905

radio = NRF905()
try:
    print("esperando paquetes...")
    while True:
        payload = radio.receive(timeout=5.0)
        if payload is None:
            print("(nada en 5s, sigo esperando)")
            continue
        texto = payload.rstrip(b"\x00")
        print(f"recibido: {texto!r}  (crudo: {payload.hex(' ')})")
except KeyboardInterrupt:
    pass
finally:
    radio.close()
