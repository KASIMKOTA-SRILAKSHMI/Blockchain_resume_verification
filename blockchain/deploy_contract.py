from solcx import compile_standard, install_solc
from web3 import Web3
import json
import os

# Install Solidity compiler
install_solc("0.8.0")

# Load the contract
contract_path = "blockchain/ResumeRegistry.sol"
with open(contract_path, "r") as file:
    source_code = file.read()

compiled_sol = compile_standard(
    {
        "language": "Solidity",
        "sources": {"ResumeRegistry.sol": {"content": source_code}},
        "settings": {
            "outputSelection": {
                "*": {"*": ["abi", "metadata", "evm.bytecode", "evm.sourceMap"]}
            }
        },
    },
    solc_version="0.8.0",
)

# Save ABI
abi = compiled_sol["contracts"]["ResumeRegistry.sol"]["ResumeRegistry"]["abi"]
bytecode = compiled_sol["contracts"]["ResumeRegistry.sol"]["ResumeRegistry"]["evm"]["bytecode"]["object"]

os.makedirs("blockchain/build", exist_ok=True)
with open("blockchain/build/ResumeRegistry_abi.json", "w") as f:
    json.dump(abi, f)

# Connect Ganache
web3 = Web3(Web3.HTTPProvider("http://127.0.0.1:7545"))
web3.eth.default_account = web3.eth.accounts[0]

# Deploy contract
ResumeRegistry = web3.eth.contract(abi=abi, bytecode=bytecode)
tx_hash = ResumeRegistry.constructor().transact()
tx_receipt = web3.eth.wait_for_transaction_receipt(tx_hash)

with open("blockchain/build/contract_address.txt", "w") as f:
    f.write(tx_receipt.contractAddress)

print("Contract deployed at:", tx_receipt.contractAddress)
print("ABI saved → blockchain/build/ResumeRegistry_abi.json")
