pragma solidity ^0.8.0;

contract ResumeRegistry {
    event EntryAdded(bytes32 indexed userHash, bytes32 vcHash);

    function addEntry(bytes32 userHash, bytes32 vcHash) external {
        emit EntryAdded(userHash, vcHash);
    }
}
