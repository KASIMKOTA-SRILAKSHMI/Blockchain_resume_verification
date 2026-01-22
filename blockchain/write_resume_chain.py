import json
from blockchain.web3_conn import web3, DEFAULT_ACCOUNT, RECEIVER_ACCOUNT

def write_resume_to_blockchain(resume_dict):
    try:
        resume_json = json.dumps(resume_dict)
        data_bytes = resume_json.encode()

        tx_hash = web3.eth.send_transaction({
            "from": DEFAULT_ACCOUNT,
            "to": RECEIVER_ACCOUNT,
            "value": 0,
            "data": data_bytes
        })

        return tx_hash.hex()

    except Exception as e:
        print("Blockchain error:", e)
        return None
