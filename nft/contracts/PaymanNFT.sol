// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;
import "@openzeppelin/contracts/token/ERC721/ERC721.sol";
import "@openzeppelin/contracts/access/Ownable.sol";
import "@openzeppelin/contracts/utils/ReentrancyGuard.sol";
import "@openzeppelin/contracts/utils/Strings.sol";

contract PaymanNFT is ERC721, Ownable, ReentrancyGuard {
    using Strings for uint256;
    uint256 public constant MAX_SUPPLY = 100;
    uint256 public constant MINT_PRICE = 0.05 ether;
    uint256 public nextTokenId = 1;
    string private baseTokenURI;
    error SoldOut();
    error IncorrectPayment();
    error NothingToWithdraw();
    error TransferFailed();
    error InvalidRecipient();
    event BaseURIChanged(string newBaseURI);
    event ProceedsWithdrawn(address indexed recipient, uint256 amount);

    constructor(address initialOwner, string memory initialBaseURI)
        ERC721("Payman NFT", "PAYMAN") Ownable(initialOwner) {
        baseTokenURI = initialBaseURI;
    }

    function mint() external payable {
        if (nextTokenId > MAX_SUPPLY) revert SoldOut();
        if (msg.value != MINT_PRICE) revert IncorrectPayment();
        uint256 tokenId = nextTokenId++;
        _safeMint(msg.sender, tokenId);
    }

    function tokenURI(uint256 tokenId) public view override returns (string memory) {
        _requireOwned(tokenId);
        return string.concat(baseTokenURI, tokenId.toString(), ".json");
    }

    function setBaseURI(string calldata newBaseURI) external onlyOwner {
        baseTokenURI = newBaseURI;
        emit BaseURIChanged(newBaseURI);
    }

    function withdraw(address payable recipient) external onlyOwner nonReentrant {
        if (recipient == address(0)) revert InvalidRecipient();
        uint256 amount = address(this).balance;
        if (amount == 0) revert NothingToWithdraw();
        (bool success, ) = recipient.call{value: amount}("");
        if (!success) revert TransferFailed();
        emit ProceedsWithdrawn(recipient, amount);
    }
}