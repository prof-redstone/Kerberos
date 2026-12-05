
#!/usr/bin/env python3
import sys
from pathlib import Path


def convert(line):
    fields = line.strip().split("$")

    if len(fields) == 7 and fields[1] == "krb5asrep":
        # Impacket 0.13.1 :
        # $krb5asrep$18$user$REALM$part1$part2
        _, _, etype, user, realm, part1, part2 = fields
        encrypted_hex = part1 + part2

    elif len(fields) == 5 and fields[1] == "krb5asrep":
        # Variante :
        # $krb5asrep$18$user@REALM:part1$part2
        _, _, etype, principal_part, part2 = fields
        principal, part1 = principal_part.rsplit(":", 1)
        user, realm = principal.rsplit("@", 1)
        encrypted_hex = part1 + part2

    else:
        return None

    if etype not in ("17", "18"):
        return None

    encrypted = bytes.fromhex(encrypted_hex)
    if len(encrypted) <= 12:
        raise ValueError("Donnees AS-REP trop courtes")

    ciphertext = encrypted[:-12].hex()
    checksum = encrypted[-12:].hex()

    salt = realm.upper() + user

    return (
        f"$krb5asrep${etype}${salt}"
        f"${ciphertext}${checksum}"
    )


def main():
    if len(sys.argv) != 3:
        print(
            "Usage: python3 fix_asrep_aes.py "
            "ENTREE SORTIE"
        )
        sys.exit(1)

    input_path = Path(sys.argv[1])
    output_path = Path(sys.argv[2])

    converted = []

    for line in input_path.read_text().splitlines():
        if not line.strip():
            continue

        result = convert(line)

        if result:
            converted.append(result)
        else:
            print("[-] Format non AES 17/18 : ligne ignoree")

    if not converted:
        sys.exit("Aucun AS-REP AES 17/18 reconnu")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(converted) + "\n")

    print(f"[OK] {len(converted)} AS-REP convertie(s)")


if __name__ == "__main__":
    main()
