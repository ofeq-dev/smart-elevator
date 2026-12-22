"""ESP32 boot script: join Wi-Fi with modem power saving off, print the IP, serve ETD on PORT.

connect() and start() take the board modules as arguments so the PC tests can fake them."""
import time

PORT = 3333


def connect(network, ssid, password, timeout_s=20, sleep=time.sleep):
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    pm = getattr(wlan, "PM_NONE", None)
    if pm is None:
        pm = 0
    wlan.config(pm=pm)
    if not wlan.isconnected():
        wlan.connect(ssid, password)
    for _ in range(int(timeout_s / 0.25)):
        if wlan.isconnected():
            return wlan.ifconfig()[0]
        sleep(0.25)
    if wlan.isconnected():
        return wlan.ifconfig()[0]
    raise OSError("could not join Wi-Fi network %s" % ssid)


def start(network, secrets, server, make_allocator, sleep=time.sleep):
    ip = connect(network, secrets.WIFI_SSID, secrets.WIFI_PASSWORD, sleep=sleep)
    print("allocator listening on %s:%d" % (ip, PORT))
    server.serve_forever(server.listen("0.0.0.0", PORT), make_allocator)


def main():
    import network
    import wifi_secrets
    import server
    from elevator.core.allocators import EtdAllocator
    start(network, wifi_secrets, server, EtdAllocator)


if __name__ == "__main__":
    main()
