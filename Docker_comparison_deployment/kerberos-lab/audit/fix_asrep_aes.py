#!/usr/bin/env python3
"""Corrige l'export Impacket GetNPUsers -format hashcat de AS-REP AES 17/18 pour John Jumbo.
Usage : python3 fix_asrep_aes.py asrep-raw.txt asrep-john.txt
Sélectionne uniquement les lignes générées en laboratoire pour les types AES.
"""
import argparse
from pathlib import Path


def convert(line):
    fields = line.strip().split('$')
    if len(fields) != 5 or fields[1] != 'krb5asrep' or fields[2] not in ('17', '18'):
        return None
    etype = fields[2]
    principal, first_hex = fields[3].rsplit(':', 1)
    user, realm = principal.rsplit('@', 1)
    encrypted = bytes.fromhex(first_hex + fields[4])
    if len(encrypted) < 32:
        raise ValueError('Données AS-REP trop courtes')
    salt = realm.upper() + user
    return f'$krb5asrep${etype}${salt}${encrypted[:-12].hex()}${encrypted[-12:].hex()}'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('source')
    ap.add_argument('destination')
    args = ap.parse_args()
    converted = []
    for line in Path(args.source).read_text(encoding='utf-8').splitlines():
        if line.startswith('$krb5asrep$'):
            result = convert(line)
            if result:
                converted.append(result)
            else:
                print('[-] Format non AES 17/18 : ligne ignorée')
    if not converted:
        raise SystemExit('Aucun AS-REP AES 17/18 reconnu')
    Path(args.destination).write_text('\n'.join(converted) + '\n', encoding='utf-8')
    print(f'[OK] {len(converted)} ligne(s) AES convertie(s) pour John Jumbo : {args.destination}')


if __name__ == '__main__':
    main()
