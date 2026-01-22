# blockchain/web3_config.py
"""
Safe Web3 configuration helpers.

- Constructs the Web3 object at import time (safe).
- DOES NOT call RPC (like web3.eth.accounts[0]) at import time.
- Exposes helpers: is_connected(), get_accounts(), get_default_account(), get_contract(), ensure_connection_or_raise().
- Reads GANACHE_RPC and CONTRACT_ADDRESS from environment variables when present.
"""

import os
from typing import Optional, List
from web3 import Web3, HTTPProvider
from web3.contract import Contract

# ---------- configuration ----------
GANACHE_URL = os.environ.get("GANACHE_RPC", "http://127.0.0.1:7545")
CONTRACT_ADDRESS = os.environ.get("CONTRACT_ADDRESS", "0x4736fb6954cF97D678A4EF5C9331da091523843B")

CONTRACT_ABI = [
    {
        "anonymous": False,
        "inputs": [
            {"indexed": True, "internalType": "bytes32", "name": "userHash", "type": "bytes32"},
            {"indexed": False, "internalType": "bytes32", "name": "vcHash", "type": "bytes32"}
        ],
        "name": "EntryAdded",
        "type": "event"
    },
    {
        "inputs": [
            {"internalType": "bytes32", "name": "userHash", "type": "bytes32"},
            {"internalType": "bytes32", "name": "vcHash", "type": "bytes32"}
        ],
        "name": "addEntry",
        "outputs": [],
        "stateMutability": "nonpayable",
        "type": "function"
    }
]

# ---------- Web3 instance (no RPC call) ----------
web3 = Web3(HTTPProvider(GANACHE_URL))


# ---------- helpers (call these at runtime) ----------
def is_connected() -> bool:
    """Return True if the RPC endpoint is reachable."""
    try:
        return web3.isConnected()
    except Exception:
        return False


def get_accounts() -> List[str]:
    """
    Return list of accounts from the node. This performs an RPC call,
    so call it at runtime (not at import time) and handle failures.
    """
    try:
        return web3.eth.accounts
    except Exception:
        return []


def get_default_account() -> Optional[str]:
    """
    Return the first account if available, otherwise None.
    Use this inside functions (not at import time).
    """
    accounts = get_accounts()
    return accounts[0] if accounts else None


def get_contract() -> Contract:
    """
    Return a web3 Contract object for CONTRACT_ADDRESS and CONTRACT_ABI.
    Creating the contract object does not make an RPC call; contract calls/txs do.
    """
    # it's good to ensure checksum address when passing to contract()
    try:
        addr = Web3.toChecksumAddress(CONTRACT_ADDRESS)
    except Exception:
        addr = CONTRACT_ADDRESS
    return web3.eth.contract(address=addr, abi=CONTRACT_ABI)


def ensure_connection_or_raise():
    """Raise a clear error if the RPC is not available (use in code paths that must connect)."""
    if not is_connected():
        raise ConnectionError(f"Blockchain RPC unreachable at {GANACHE_URL}. Start Ganache or set GANACHE_RPC correctly.")
