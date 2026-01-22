# userapp/utils/web3_helpers.py
import os
import json
import traceback
from typing import Optional, Dict, Any

from web3 import Web3
from hexbytes import HexBytes

# import safe web3 helpers (these do NOT perform RPC at import time)
from blockchain.web3_conn import web3, is_connected, get_contract, get_default_account

# Optionally set PRIVATE_KEY in env (dev only). If set, code will sign transactions.
PRIVATE_KEY = os.environ.get("GANACHE_PRIVATE_KEY")  # or read from Django settings

def _hexify(v):
    if isinstance(v, (bytes, HexBytes)):
        return v.hex()
    return v

def _make_receipt_serializable(receipt) -> Dict[str, Any]:
    """
    Convert HexBytes/bytes inside receipt to hex strings, keep ints as-is.
    """
    r = dict(receipt)
    out = {}
    for k, v in r.items():
        if isinstance(v, (bytes, HexBytes)):
            out[k] = v.hex()
        elif isinstance(v, list):
            new_list = []
            for item in v:
                if isinstance(item, dict):
                    new_item = {}
                    for kk, vv in item.items():
                        if isinstance(vv, (bytes, HexBytes)):
                            new_item[kk] = vv.hex()
                        else:
                            new_item[kk] = vv
                    new_list.append(new_item)
                else:
                    new_list.append(item)
            out[k] = new_list
        else:
            out[k] = v
    return out

def send_add_entry_tx(user_hash_bytes: bytes, vc_hash_bytes: bytes, gas: int = 3000000, gas_price_gwei: int = 20, timeout: int = 120) -> Dict[str, Any]:
    """
    Send addEntry(userHash, vcHash) to the contract and wait for receipt.
    - user_hash_bytes and vc_hash_bytes must be bytes (length 32 for bytes32).
    Returns a dict: { "tx_hash": "<0x...>", "receipt": { ... } } on success.
    Raises RuntimeError on failures (caller should catch and handle).
    """
    # Defensive checks
    if not is_connected():
        raise RuntimeError("Blockchain RPC unreachable. Start Ganache or set GANACHE_RPC.")

    sender = get_default_account()
    if not sender:
        raise RuntimeError("No default account available from node. Start Ganache with unlocked accounts or set up PRIVATE_KEY.")

    contract = get_contract()

    try:
        # Build transaction (contract call)
        nonce = web3.eth.get_transaction_count(sender)
        tx_dict = contract.functions.addEntry(user_hash_bytes, vc_hash_bytes).buildTransaction({
            "from": sender,
            "nonce": nonce,
            "gas": gas,
            "gasPrice": web3.toWei(gas_price_gwei, "gwei"),
        })

        # Send: sign if PRIVATE_KEY available, otherwise attempt send_transaction (requires unlocked account)
        if PRIVATE_KEY:
            signed = web3.eth.account.sign_transaction(tx_dict, private_key=PRIVATE_KEY)
            tx_hash = web3.eth.send_raw_transaction(signed.rawTransaction)
        else:
            # This will work only if the node (Ganache) has unlocked the `sender`.
            tx_hash = web3.eth.send_transaction(tx_dict)

        # Wait for receipt
        receipt = web3.eth.wait_for_transaction_receipt(tx_hash, timeout=timeout)

        receipt_json = _make_receipt_serializable(receipt)

        return {
            "tx_hash": Web3.toHex(tx_hash) if not isinstance(tx_hash, str) else tx_hash,
            "receipt": receipt_json
        }

    except Exception as e:
        # Provide useful debug info while keeping the exception type generic for caller
        tb = traceback.format_exc()
        # Optionally log tb somewhere. For now raise RuntimeError with message.
        raise RuntimeError(f"Failed to send addEntry tx: {e}\n\n{tb}")

# Example helper: convenience wrapper to accept hex strings for user/resume hashes
def send_add_entry_tx_from_hex(user_hash_hex: str, vc_hash_hex: str, **kwargs) -> Dict[str, Any]:
    """
    Accept hex strings (with or without 0x) and call send_add_entry_tx.
    """
    if user_hash_hex.startswith("0x"):
        user_hash_hex = user_hash_hex[2:]
    if vc_hash_hex.startswith("0x"):
        vc_hash_hex = vc_hash_hex[2:]

    user_bytes = bytes.fromhex(user_hash_hex)
    vc_bytes = bytes.fromhex(vc_hash_hex)

    return send_add_entry_tx(user_bytes, vc_bytes, **kwargs)
