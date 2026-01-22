import os
import requests
from typing import IO


PINATA_API_KEY = os.getenv('PINATA_API_KEY')
PINATA_SECRET = os.getenv('PINATA_SECRET')
PIN_FILE_URL = "https://api.pinata.cloud/pinning/pinFileToIPFS"
PIN_JSON_URL = "https://api.pinata.cloud/pinning/pinJSONToIPFS"


# Example local file path (from your project uploads). This path will be transformed to a URL in your environment.
# Example: /mnt/data/31da4b59-ffa5-424c-8bb1-b6890b62f0b3.png
SAMPLE_FILE_PATH = "/mnt/data/31da4b59-ffa5-424c-8bb1-b6890b62f0b3.png"




def pin_file_to_ipfs(file_obj: IO, filename: str) -> str:

    if not PINATA_API_KEY or not PINATA_SECRET:
    # Dev fallback: return a dummy CID so your flow continues while developing.
       return "QmDummyFileCid123"


    headers = {
       "pinata_api_key": PINATA_API_KEY,
       "pinata_secret_api_key": PINATA_SECRET,
    }
    files = {"file": (filename, file_obj)}
    resp = requests.post(PIN_FILE_URL, files=files, headers=headers, timeout=60)
    resp.raise_for_status()
    data = resp.json()
    return data.get("IpfsHash")




def pin_json_to_ipfs(json_obj: dict) -> str:

    if not PINATA_API_KEY or not PINATA_SECRET:
       return "QmDummyJsonCid456"


    headers = {
      "pinata_api_key": PINATA_API_KEY,
      "pinata_secret_api_key": PINATA_SECRET,
      "Content-Type": "application/json",
    }
    resp = requests.post(PIN_JSON_URL, json=json_obj, headers=headers, timeout=60)
    resp.raise_for_status()
    return resp.json().get("IpfsHash")