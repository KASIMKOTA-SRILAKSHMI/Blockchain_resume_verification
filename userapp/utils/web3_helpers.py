# userapp/utils/web3_helpers.py
import traceback
import logging
from typing import Optional, Any, List
from web3 import Web3
from web3._utils.events import get_event_data  # used only in fallback decoding (safe if available)

from blockchain.web3_conn import web3, contract, get_default_account, GANACHE_URL, get_contract as _get_contract

logger = logging.getLogger(__name__)

def get_contract():
    """
    Thin wrapper to return the contract object (if available) from blockchain.web3_conn.
    Callers may import get_contract from this module for convenience.
    """
    try:
        # prefer contract exported from web3_conn
        if contract is not None:
            return contract
    except Exception:
        pass
    try:
        return _get_contract()
    except Exception:
        return None


def _build_tx_from_func(func, tx_params: dict):
    """
    Build transaction dict from a ContractFunction using whichever API is available.
    """
    # prefer snake_case (web3 v6+)
    if hasattr(func, "build_transaction"):
        return func.build_transaction(tx_params)
    # fallback to camelCase (web3 v5)
    if hasattr(func, "buildTransaction"):
        return func.buildTransaction(tx_params)
    # if neither available, return None to indicate fallback is needed
    return None


def _try_transact(func, tx_params: dict):
    """
    Try to call func.transact(...) if present (works with unlocked Ganache accounts).
    Returns transaction hash if succeeded, otherwise None.
    """
    try:
        if hasattr(func, "transact"):
            return func.transact(tx_params)
    except Exception:
        # swallow here; caller will try other flows
        pass
    return None


def send_add_entry_tx(user_hash_bytes: bytes,
                      vc_hash_bytes: bytes,
                      from_address: Optional[str] = None,
                      private_key: Optional[str] = None,
                      gas: int = 3000000,
                      wait_receipt: bool = True,
                      timeout: int = 120):
    """
    Send contract addEntry(userHash, vcHash).

    - If private_key is provided: build -> sign -> send_raw_transaction
    - Otherwise try func.transact({'from': address}) (Ganache unlocked accounts)
    - Otherwise buildTransaction/build_transaction -> send_transaction (requires unlocked)
    Returns transaction receipt (if wait_receipt True) or tx hash.
    """
    if get_contract() is None:
        raise RuntimeError("Contract object is not available (contract is None). Check CONTRACT_ADDRESS/ABI in web3_conn.")

    # choose from address
    if not from_address:
        from_address = get_default_account()
    if not from_address:
        raise RuntimeError("No from_address provided and no default account available from the node.")

    func = get_contract().functions.addEntry(user_hash_bytes, vc_hash_bytes)

    # Try transact() first (unlocked Ganache accounts)
    try:
        tx_hash = _try_transact(func, {"from": from_address})
        if tx_hash:
            if wait_receipt:
                return web3.eth.wait_for_transaction_receipt(tx_hash, timeout=timeout)
            return tx_hash
    except Exception:
        # keep trying other flows
        pass

    # Build a transaction dict (works if node not unlocked or we want to sign)
    tx_params = {
        "from": from_address,
        "nonce": web3.eth.get_transaction_count(from_address),
        "gas": gas,
        # prefer web3.eth.gas_price; if not available, fallback
        "gasPrice": getattr(web3.eth, "gas_price", None) or getattr(web3.eth, "gasPrice", None) or web3.toWei(20, "gwei")
    }

    # attempt to build using whichever method available
    tx_dict = _build_tx_from_func(func, tx_params)
    if tx_dict is None:
        # As last resort, try to call transact with same tx_params (some versions accept transact only)
        try:
            tx_hash = func.transact(tx_params)
            if wait_receipt:
                return web3.eth.wait_for_transaction_receipt(tx_hash, timeout=timeout)
            return tx_hash
        except Exception as e:
            tb = traceback.format_exc()
            raise RuntimeError(f"Failed to build or transact addEntry tx: {e}\n\n{tb}")

    # If private key provided, sign + send raw
    if private_key:
        signed = web3.eth.account.sign_transaction(tx_dict, private_key=private_key)
        raw = signed.rawTransaction
        tx_hash = web3.eth.send_raw_transaction(raw)
        if wait_receipt:
            return web3.eth.wait_for_transaction_receipt(tx_hash, timeout=timeout)
        return tx_hash

    # No private key: try direct send_transaction (node must accept it / unlocked)
    try:
        tx_hash = web3.eth.send_transaction(tx_dict)
        if wait_receipt:
            return web3.eth.wait_for_transaction_receipt(tx_hash, timeout=timeout)
        return tx_hash
    except Exception as e:
        tb = traceback.format_exc()
        raise RuntimeError(f"Failed to send addEntry tx (send_transaction failed): {e}\n\n{tb}")


def send_add_entry_tx_from_hex(user_hash_hex: str,
                               vc_hash_hex: str,
                               **kwargs):
    """
    Accept hex strings (0x...) for user_hash and vc_hash and forward to send_add_entry_tx.
    """
    try:
        # Use Web3.toBytes to allow 0x-prefixed hex. Ensure it's 32 bytes (bytes32)
        user_bytes = Web3.toBytes(hexstr=user_hash_hex)
        vc_bytes = Web3.toBytes(hexstr=vc_hash_hex)
    except Exception:
        # fallback: try plain bytes.fromhex (strip 0x)
        def _hex_to_bytes(h):
            if h.startswith("0x"):
                h = h[2:]
            return bytes.fromhex(h)
        user_bytes = _hex_to_bytes(user_hash_hex)
        vc_bytes = _hex_to_bytes(vc_hash_hex)

    return send_add_entry_tx(user_bytes, vc_bytes, **kwargs)


# ----------------- NEW: extract vcHash from receipt -----------------
def extract_vc_hash_from_receipt(receipt: Any) -> Optional[str]:
    """
    Given a transaction receipt (AttributeDict from web3.py or a dict parsed from JSON),
    attempt to decode the EntryAdded event and return the vcHash as a 0x-prefixed hex string.
    Returns None if no matching event found.

    Works with web3.py v5 and v6 shapes and handles both AttributeDict and dict forms.
    """
    try:
        contract_obj = get_contract()
        if contract_obj is None:
            logger.warning("extract_vc_hash_from_receipt: contract object unavailable")
            return None
    except Exception as e:
        logger.exception("extract_vc_hash_from_receipt: unable to get contract: %s", e)
        return None

    events: List[Any] = []
    # Try the easy decoding paths (v6 then v5)
    try:
        events = contract_obj.events.EntryAdded.process_receipt(receipt)
    except Exception:
        try:
            events = contract_obj.events.EntryAdded().processReceipt(receipt)
        except Exception:
            # fallback: iterate logs and attempt processLog
            events = []
            logs = getattr(receipt, "logs", None) or (receipt.get("logs") if isinstance(receipt, dict) else None) or []
            for log in logs:
                try:
                    ev = contract_obj.events.EntryAdded().processLog(log)
                    events.append(ev)
                except Exception:
                    try:
                        ev = contract_obj.events.EntryAdded.processLog(log)
                        events.append(ev)
                    except Exception:
                        # last fallback: try manual decode via get_event_data if available
                        try:
                            # build event ABI
                            event_abi = next(a for a in (contract_obj.abi or []) if a.get("type") == "event" and a.get("name") == "EntryAdded")
                            # topic0 is log['topics'][0]
                            evdata = get_event_data(Web3.codec, event_abi, log)
                            events.append(evdata)
                        except Exception:
                            # ignore logs we can't decode
                            continue

    if not events:
        return None

    # Use first matched event
    ev = events[0]
    # ev may be EventData-like, or AttributeDict with .args, or dict with 'args'
    args = None
    if isinstance(ev, dict):
        args = ev.get("args") or ev.get("arguments") or ev
    else:
        args = getattr(ev, "args", None) or getattr(ev, "arguments", None) or ev

    got_vc = None
    if isinstance(args, dict):
        got_vc = args.get("vcHash") or args.get("vc_hash") or args.get("vc")
    else:
        try:
            got_vc = getattr(args, "vcHash", None)
        except Exception:
            got_vc = None

    if got_vc is None:
        return None

    # Normalize to 0x-prefixed hex
    try:
        if isinstance(got_vc, (bytes, bytearray)) or hasattr(got_vc, "hex"):
            return Web3.toHex(got_vc)
        else:
            s = str(got_vc)
            return s if s.startswith("0x") else "0x" + s
    except Exception as e:
        logger.exception("extract_vc_hash_from_receipt: failed to normalize vc value: %s", e)
        s = str(got_vc)
        return s if s.startswith("0x") else "0x" + s
