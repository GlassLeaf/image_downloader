"""Fixed signature profiles for version 2 plugin manifests."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from hashlib import sha512

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, ed448

from .plugin_files import canonical_rfc8785

SIGNATURE_FORMAT_V2 = "jcs-detached-v2"
SIGNATURE_PROFILES = {
    "ml-dsa-65": ("ml-dsa-65",),
    "ml-dsa-65-ed448": ("ml-dsa-65", "ed448"),
    "ml-dsa-65-p384": ("ml-dsa-65", "ecdsa-p384-sha384"),
}
_KEY_BYTES = {"ml-dsa-65": 1952, "ed448": 57, "ecdsa-p384-sha384": 97}
_SIGNATURE_BYTES = {"ml-dsa-65": (3309, 3309), "ed448": (114, 114), "ecdsa-p384-sha384": (8, 104)}


def _decode(value: object, minimum: int, maximum: int) -> bytes:
    if not isinstance(value, str) or len(value) > 4 * ((maximum + 2) // 3):
        raise ValueError("invalid signature encoding")
    decoded = base64.b64decode(value, validate=True)
    if not minimum <= len(decoded) <= maximum or base64.b64encode(decoded).decode("ascii") != value:
        raise ValueError("invalid signature encoding")
    return decoded


@dataclass(frozen=True, slots=True)
class SigningKeys:
    profile: str
    public_keys: tuple[str, ...]

    @classmethod
    def parse(cls, profile: object, keys: object) -> SigningKeys:
        if not isinstance(profile, str) or profile not in SIGNATURE_PROFILES or not isinstance(keys, list):
            raise ValueError("invalid signature profile")
        algorithms = SIGNATURE_PROFILES[profile]
        if len(keys) != len(algorithms):
            raise ValueError("invalid number of public keys")
        public_keys = []
        for algorithm, key in zip(algorithms, keys, strict=True):
            if not isinstance(key, dict) or set(key) != {"algorithm", "public_key"} or key["algorithm"] != algorithm:
                raise ValueError("invalid public key algorithm or order")
            raw = _decode(key["public_key"], _KEY_BYTES[algorithm], _KEY_BYTES[algorithm])
            if algorithm == "ecdsa-p384-sha384" and raw[0] != 4:
                raise ValueError("P-384 key is not an uncompressed point")
            public_keys.append(key["public_key"])
        return cls(profile, tuple(public_keys))

    @property
    def algorithms(self) -> tuple[str, ...]:
        return SIGNATURE_PROFILES[self.profile]

    def as_json(self) -> list[dict[str, str]]:
        return [
            {"algorithm": algorithm, "public_key": public}
            for algorithm, public in zip(self.algorithms, self.public_keys, strict=True)
        ]

    @property
    def fingerprint(self) -> str:
        payload = canonical_rfc8785({"profile": self.profile, "keys": self.as_json()})
        return "sha512:" + sha512(b"image-downloader/plugin-key-set/v2\0" + payload).hexdigest()

    def signing_bytes(self, manifest: object) -> bytes:
        return b"image-downloader/plugin-manifest/jcs-detached-v2\0" + canonical_rfc8785(
            {
                "signature_format": SIGNATURE_FORMAT_V2,
                "profile": self.profile,
                "manifest": manifest,
                "keys": self.as_json(),
            }
        )

    def parse_signatures(self, signatures: object) -> tuple[bytes, ...]:
        if not isinstance(signatures, list) or len(signatures) != len(self.algorithms):
            raise ValueError("missing or additional signature")
        return tuple(
            _decode(value, *_SIGNATURE_BYTES[algorithm])
            for algorithm, value in zip(self.algorithms, signatures, strict=True)
        )

    def verify(self, payload: bytes, signatures: tuple[bytes, ...]) -> None:
        for algorithm, public, signature in zip(self.algorithms, self.public_keys, signatures, strict=True):
            raw = base64.b64decode(public, validate=True)
            if algorithm == "ml-dsa-65":
                from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA65PublicKey

                MLDSA65PublicKey.from_public_bytes(raw).verify(signature, payload)
            elif algorithm == "ed448":
                ed448.Ed448PublicKey.from_public_bytes(raw).verify(signature, payload)
            elif algorithm == "ecdsa-p384-sha384":
                key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP384R1(), raw)
                key.verify(signature, payload, ec.ECDSA(hashes.SHA384()))
            else:
                raise ValueError("unsupported signature algorithm")
