"""Minimal Ethereum crypto for the P2P lab: Keccak-256, RLP, keys, legacy tx signing.

No third-party Ethereum library is installed, so this module implements the few
primitives the lab needs:
- keccak256 (the original Keccak padding, not NIST SHA3-256);
- RLP encoding of bytes / ints / lists;
- secp256k1 private keys -> addresses (via the `ecdsa` package);
- EIP-155 legacy transaction signing (low-s, recovery id), used to pre-sign the
  transactions of the benign bursts and of the P2P flood.
"""
from __future__ import annotations

import hashlib

from ecdsa import SECP256k1, SigningKey
from ecdsa.rfc6979 import generate_k

# --- Keccak-256 ---------------------------------------------------------------
_RC = [0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000,
       0x000000000000808B, 0x0000000080000001, 0x8000000080008081, 0x8000000000008009,
       0x000000000000008A, 0x0000000000000088, 0x0000000080008009, 0x000000008000000A,
       0x000000008000808B, 0x800000000000008B, 0x8000000000008089, 0x8000000000008003,
       0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
       0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008]
_ROT = [[0, 36, 3, 41, 18], [1, 44, 10, 45, 2], [62, 6, 43, 15, 61],
        [28, 55, 25, 21, 56], [27, 20, 39, 8, 14]]
_M = (1 << 64) - 1


def _rol(v, n):
    return ((v << n) | (v >> (64 - n))) & _M if n else v


def _keccak_f(a):
    for rc in _RC:
        c = [a[x][0] ^ a[x][1] ^ a[x][2] ^ a[x][3] ^ a[x][4] for x in range(5)]
        d = [c[(x - 1) % 5] ^ _rol(c[(x + 1) % 5], 1) for x in range(5)]
        a = [[a[x][y] ^ d[x] for y in range(5)] for x in range(5)]
        b = [[0] * 5 for _ in range(5)]
        for x in range(5):
            for y in range(5):
                b[y][(2 * x + 3 * y) % 5] = _rol(a[x][y], _ROT[x][y])
        a = [[b[x][y] ^ ((~b[(x + 1) % 5][y]) & b[(x + 2) % 5][y]) for y in range(5)] for x in range(5)]
        a[0][0] ^= rc
    return a


def keccak256(data: bytes) -> bytes:
    rate = 136
    msg = bytearray(data)
    pad = rate - len(msg) % rate
    msg += b"\x01" + b"\x00" * (pad - 2) + b"\x80" if pad > 1 else b"\x81"
    a = [[0] * 5 for _ in range(5)]
    for off in range(0, len(msg), rate):
        block = msg[off:off + rate]
        for i in range(rate // 8):
            x, y = i % 5, i // 5
            a[x][y] ^= int.from_bytes(block[8 * i:8 * i + 8], "little")
        a = _keccak_f(a)
    out = b"".join(a[i % 5][i // 5].to_bytes(8, "little") for i in range(4))
    return out


# --- RLP ----------------------------------------------------------------------
def _int_bytes(v: int) -> bytes:
    return v.to_bytes((v.bit_length() + 7) // 8, "big") if v else b""


def _len_prefix(n: int, short: int) -> bytes:
    if n < 56:
        return bytes([short + n])
    b = _int_bytes(n)
    return bytes([short + 55 + len(b)]) + b


def rlp(item) -> bytes:
    if isinstance(item, int):
        item = _int_bytes(item)
    if isinstance(item, (bytes, bytearray)):
        if len(item) == 1 and item[0] < 0x80:
            return bytes(item)
        return _len_prefix(len(item), 0x80) + bytes(item)
    payload = b"".join(rlp(x) for x in item)
    return _len_prefix(len(payload), 0xC0) + payload


# --- keys and transactions ----------------------------------------------------
def key_from_seed(seed: str) -> bytes:
    """Deterministic lab private key (never use outside the isolated lab)."""
    while True:
        k = hashlib.sha256(seed.encode()).digest()
        if 0 < int.from_bytes(k, "big") < SECP256k1.order:
            return k
        seed += "'"


def address(priv: bytes) -> str:
    vk = SigningKey.from_string(priv, curve=SECP256k1).get_verifying_key()
    return "0x" + keccak256(vk.to_string())[-20:].hex()


class Signer:
    def __init__(self, priv: bytes):
        self.sk = SigningKey.from_string(priv, curve=SECP256k1)
        self.vk = self.sk.get_verifying_key()
        self.d = int.from_bytes(priv, "big")
        self.addr = "0x" + keccak256(self.vk.to_string())[-20:].hex()

    def sign_legacy(self, chain_id: int, nonce: int, gas_price: int, gas: int, to: str,
                    value: int, data: bytes = b"") -> bytes:
        """EIP-155 signature. R = k*G gives the recovery id directly (y parity)."""
        to_b = bytes.fromhex(to[2:])
        h = keccak256(rlp([nonce, gas_price, gas, to_b, value, data, chain_id, 0, 0]))
        n = SECP256k1.order
        e = int.from_bytes(h, "big")
        k = generate_k(n, self.d, hashlib.sha256, h)
        R = SECP256k1.generator * k
        r = R.x() % n
        s = pow(k, -1, n) * (e + r * self.d) % n
        rec = R.y() & 1
        if s > n // 2:                      # low-s rule (EIP-2): s -> n - s flips the parity
            s, rec = n - s, rec ^ 1
        v = chain_id * 2 + 35 + rec
        return rlp([nonce, gas_price, gas, to_b, value, data, v, r, s])


if __name__ == "__main__":
    assert keccak256(b"").hex() == "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"
    assert keccak256(b"abc").hex() == "4e03657aea45a94fc7d47ba826c8d667c0d1e6e33a64a036ec44f58fa12d6c45"
    # well-known test vector: private key 1 -> address 0x7e5f...bdf
    assert address((1).to_bytes(32, "big")) == "0x7e5f4552091a69125d5dfcb7b8c2659029395bdf"
    print("ethcrypto self-test ok")
