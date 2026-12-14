"""Network processes: every entity is a separate OS process talking over TCP.

    provision.py     factory step: create keys/credentials for both schemes (.state/)
    base_station.py  BS server
    cluster_head.py  CH server (client of the BS)
    sensor_node.py   SN client: handshake, then sends encrypted readings
    attacker.py      replays a sniffed login message over the network
    demo.py          starts everything and runs the full story
"""
