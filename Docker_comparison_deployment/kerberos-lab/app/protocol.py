"""Trames binaires avec longueur sur 4 octets (maximum 1 Mio)."""
import struct

MAX_FRAME = 1024 * 1024


def recv_exact(conn, size):
    output = bytearray()
    while len(output) < size:
        chunk = conn.recv(size - len(output))
        if not chunk:
            raise ConnectionError("Connexion fermee pendant la lecture")
        output.extend(chunk)
    return bytes(output)


def recv_frame(conn):
    (size,) = struct.unpack("!I", recv_exact(conn, 4))
    if size > MAX_FRAME:
        raise ValueError("Trame trop volumineuse")
    return recv_exact(conn, size)


def send_frame(conn, data):
    if len(data) > MAX_FRAME:
        raise ValueError("Trame trop volumineuse")
    conn.sendall(struct.pack("!I", len(data)) + data)
