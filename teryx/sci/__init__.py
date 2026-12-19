"""Listen-only kit for the Shinegle SCI serial link (SG1810 programmer <-> controller, J1-28/29).

Nothing in this package can transmit. Ports are opened through `capture.ListenPort`, which has no
write method, and the guide wires only the adapter's RX pin. See docs/shinegle-sci-sniff.md.
"""

BAUDS = (1200, 2400, 4800, 9600, 14400, 19200, 28800, 38400, 57600, 76800, 115200)
