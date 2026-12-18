"""Host tests for the shared AES-128-CCM header (components/*/bthome_aes_ccm.h).

The header is compiled with the host C++ compiler and checked against the
`cryptography` package (a dependency of esphome) as reference implementation.
"""

import os
from pathlib import Path
import shutil
import subprocess

from cryptography.hazmat.primitives.ciphers.aead import AESCCM
import pytest

COMPONENTS = Path(__file__).resolve().parent.parent / "components"
HEADER = COMPONENTS / "bthome" / "bthome_aes_ccm.h"
RECEIVER_COPY = COMPONENTS / "bthome_receiver" / "bthome_aes_ccm.h"

# Reads hex lines "enc|dec key nonce data tag_len [tag]" on stdin and prints
# "ct tag" for enc, or "ok pt" / "fail" for dec.
HARNESS = r"""
#include "bthome_aes_ccm.h"
#include <cstdio>
#include <iostream>
#include <string>
#include <vector>
using namespace esphome::bthome_crypto;
static std::vector<uint8_t> unhex(const std::string &s) {
  std::vector<uint8_t> v;
  for (size_t i = 0; i + 1 < s.size(); i += 2) v.push_back(std::stoi(s.substr(i, 2), nullptr, 16));
  return v;
}
static void hex(const uint8_t *p, size_t n) { for (size_t i = 0; i < n; i++) printf("%02x", p[i]); }
int main() {
  std::string op, k, n, d, t; size_t tl;
  while (std::cin >> op >> k >> n >> d >> tl) {
    if (d == "-") d.clear();
    auto key = unhex(k), nonce = unhex(n), data = unhex(d);
    std::vector<uint8_t> out(data.size() + 1), tag(16);
    if (op == "enc") {
      if (!aes_ccm_encrypt(key.data(), nonce.data(), nonce.size(), data.data(), data.size(), out.data(), tag.data(), tl)) { puts("fail"); continue; }
      hex(out.data(), data.size()); printf(" "); hex(tag.data(), tl); puts("");
    } else {
      std::cin >> t; auto tg = unhex(t);
      if (aes_ccm_decrypt(key.data(), nonce.data(), nonce.size(), data.data(), data.size(), out.data(), tg.data(), tl)) {
        printf("ok "); hex(out.data(), data.size()); puts("");
      } else puts("fail");
    }
  }
}
"""


def test_receiver_copy_matches():
    """bthome_receiver ships its own copy; it must stay identical."""
    assert RECEIVER_COPY.read_bytes() == HEADER.read_bytes()


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    cxx = os.environ.get("CXX") or shutil.which("g++") or shutil.which("clang++")
    if not cxx:
        pytest.skip("no host C++ compiler")
    d = tmp_path_factory.mktemp("ccm")
    src = d / "harness.cpp"
    src.write_text(HARNESS)
    exe = d / "harness"
    subprocess.run(
        [cxx, "-std=c++17", "-O1", "-Wall", "-Wextra", "-Werror", "-I", str(HEADER.parent), str(src), "-o", str(exe)],
        check=True,
    )

    def run(lines):
        res = subprocess.run([str(exe)], input="\n".join(lines) + "\n", capture_output=True, text=True, check=True)
        return res.stdout.split("\n")[: len(lines)]

    return run


def _cases():
    rnd = __import__("random").Random(1234)
    cases = []
    # BTHome shape: 13-byte nonce, 4-byte tag, payloads 0..40 bytes.
    for length in range(41):
        cases.append((rnd.randbytes(16), rnd.randbytes(13), rnd.randbytes(length), 4))
    # Other legal nonce and tag sizes, multi-block payloads.
    for nonce_len in (7, 8, 11, 12, 13):
        for tag_len in (4, 8, 16):
            cases.append((rnd.randbytes(16), rnd.randbytes(nonce_len), rnd.randbytes(rnd.randrange(0, 70)), tag_len))
    return cases


def test_encrypt_matches_reference(harness):
    cases = _cases()
    lines = [f"enc {k.hex()} {n.hex()} {p.hex() or '-'} {t}" for k, n, p, t in cases]
    for (key, nonce, pt, tag_len), out in zip(cases, harness(lines)):
        ref = AESCCM(key, tag_length=tag_len).encrypt(nonce, pt, None)
        ct, tag = (out.split(" ") + [""])[:2]
        assert ct + tag == ref.hex(), (key.hex(), nonce.hex(), pt.hex(), tag_len)


def test_decrypt_roundtrip_and_tamper(harness):
    cases = _cases()
    lines, expected = [], []
    for key, nonce, pt, tag_len in cases:
        ref = AESCCM(key, tag_length=tag_len).encrypt(nonce, pt, None)
        ct, tag = ref[:-tag_len], ref[-tag_len:]
        lines.append(f"dec {key.hex()} {nonce.hex()} {ct.hex() or '-'} {tag_len} {tag.hex()}")
        expected.append(f"ok {pt.hex()}".strip())
        bad_tag = bytes([tag[0] ^ 0x01]) + tag[1:]
        lines.append(f"dec {key.hex()} {nonce.hex()} {ct.hex() or '-'} {tag_len} {bad_tag.hex()}")
        expected.append("fail")
        if ct:
            bad_ct = bytes([ct[0] ^ 0x80]) + ct[1:]
            lines.append(f"dec {key.hex()} {nonce.hex()} {bad_ct.hex()} {tag_len} {tag.hex()}")
            expected.append("fail")
    assert [o.strip() for o in harness(lines)] == expected


def test_rejects_invalid_parameters(harness):
    key, data = "00" * 16, "00" * 4
    lines = [
        f"enc {key} {'00' * 6} {data} 4",  # nonce too short
        f"enc {key} {'00' * 14} {data} 4",  # nonce too long
        f"enc {key} {'00' * 13} {data} 3",  # odd tag length
        f"enc {key} {'00' * 13} {data} 18",  # tag too long
    ]
    assert harness(lines) == ["fail"] * 4
