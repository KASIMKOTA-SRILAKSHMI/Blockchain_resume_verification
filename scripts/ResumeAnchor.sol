// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

contract ResumeAnchor {
    mapping(address => mapping(bytes32 => bytes32)) public entries;
    event EntryAdded(address indexed anchorer, bytes32 indexed userHash, bytes32 vcHash);

    function addEntry(bytes32 userHash, bytes32 vcHash) public {
        entries[msg.sender][userHash] = vcHash;
        emit EntryAdded(msg.sender, userHash, vcHash);
    }

    function getEntry(address anchorer, bytes32 userHash) external view returns (bytes32) {
        return entries[anchorer][userHash];
    }
}
