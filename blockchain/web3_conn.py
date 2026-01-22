# blockchain/web3_conn.py
"""
Safe Web3 configuration helpers for Django app.

- Constructs the Web3 object at import time (safe).
- DOES NOT perform RPC calls at import time.
- Exposes helpers: is_connected(), get_accounts(), get_default_account(), get_contract(), ensure_connection_or_raise().
- Provides backwards-compatible aliases: `contract` (contract object) and `DEFAULT_ACCOUNT` (None by default).
"""

import os
from typing import Optional, List
from web3 import Web3, HTTPProvider
from web3.contract import Contract

# ---------- configuration (use env vars or defaults) ----------
# Set GANACHE_RPC and CONTRACT_ADDRESS in your environment to override defaults.
GANACHE_URL = os.environ.get("GANACHE_RPC", "http://127.0.0.1:7545")
CONTRACT_ADDRESS = os.environ.get("CONTRACT_ADDRESS", "0xf7BEf783b963ca26305176EC21e566326010cCfA")

# Minimal ABI for the deployed ResumeAnchor contract (paste full ABI if available)
CONTRACT_ABI = [
    {
        "inputs": [
            {"internalType": "bytes32", "name": "userHash", "type": "bytes32"},
            {"internalType": "bytes32", "name": "vcHash", "type": "bytes32"}
        ],
        "name": "addEntry",
        "outputs": [],
        "stateMutability": "nonpayable",
        "type": "function"
    },
    {
        "anonymous": False,
        "inputs": [
            {"indexed": True, "internalType": "address", "name": "anchorer", "type": "address"},
            {"indexed": True, "internalType": "bytes32", "name": "userHash", "type": "bytes32"},
            {"indexed": False, "internalType": "bytes32", "name": "vcHash", "type": "bytes32"}
        ],
        "name": "EntryAdded",
        "type": "event"
    },
    {
        "inputs": [
            {"internalType": "address", "name": "anchorer", "type": "address"},
            {"internalType": "bytes32", "name": "userHash", "type": "bytes32"}
        ],
        "name": "getEntry",
        "outputs": [{"internalType": "bytes32", "name": "", "type": "bytes32"}],
        "stateMutability": "view",
        "type": "function"
    },
    {
        "inputs": [
            {"internalType": "address", "name": "", "type": "address"},
            {"internalType": "bytes32", "name": "", "type": "bytes32"}
        ],
        "name": "entries",
        "outputs": [{"internalType": "bytes32", "name": "", "type": "bytes32"}],
        "stateMutability": "view",
        "type": "function"
    }
]

# ---------- Web3 instance (safe at import time) ----------
web3 = Web3(HTTPProvider(GANACHE_URL))


# ---------- helpers (call these at runtime) ----------
def is_connected() -> bool:
    """
    Return True if RPC is reachable. Works with multiple web3.py versions.
    """
    try:
        # preferred (web3 v6+)
        if hasattr(web3, "is_connected"):
            return web3.is_connected()
        # fallback (older camelCase)
        if hasattr(web3, "isConnected"):
            return web3.isConnected()
        # final lightweight ping: try reading block_number (this performs an RPC)
        try:
            return web3.eth.block_number is not None
        except Exception:
            return False
    except Exception:
        return False


def get_accounts() -> List[str]:
    """
    Return web3.eth.accounts or empty list if RPC unreachable.
    Note: this performs an RPC call.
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
    Creating the contract object does not call RPC.
    """
    try:
        # prefer method available in the installed web3.py
        try:
            addr = Web3.toChecksumAddress(CONTRACT_ADDRESS)
        except Exception:
            # fallback: use the address as-is (if conversion fails)
            addr = CONTRACT_ADDRESS
    except Exception:
        addr = CONTRACT_ADDRESS

    return web3.eth.contract(address=addr, abi=CONTRACT_ABI)


def ensure_connection_or_raise():
    """Raise a clear error if the RPC is not available (call inside runtime code)."""
    if not is_connected():
        raise ConnectionError(f"Blockchain RPC unreachable at {GANACHE_URL}. Start Ganache or set GANACHE_RPC correctly.")


# ---------- Backwards-compatible aliases (safe) ----------
# `contract` is created at import time but constructing it does not issue RPC calls.
try:
    contract = get_contract()
except Exception:
    contract = None

# Keep DEFAULT_ACCOUNT None to avoid RPC call at import-time.
# Code should call get_default_account() at runtime to obtain an account.
DEFAULT_ACCOUNT = None
