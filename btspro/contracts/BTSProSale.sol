// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @title BTSProSale
/// @notice Fixed-price sale: 1 BTSPro token for 1 USDT (both assumed 18 decimals).
/// @dev Use only with the verified official USDT contract on BNB Smart Chain.
interface IERC20BTSProSale {
    function balanceOf(address account) external view returns (uint256);
    function transfer(address to, uint256 amount) external returns (bool);
    function transferFrom(address from, address to, uint256 amount) external returns (bool);
}

contract BTSProSale {
    uint256 public constant TOKEN_UNIT = 1e18;
    uint256 public constant MIN_PURCHASE = 1e18; // 1 USDT
    uint256 public constant SALE_CAP = 20_000_000 * 1e18;

    IERC20BTSProSale public immutable token;
    IERC20BTSProSale public immutable usdt;
    address public immutable treasury;

    uint256 public totalSold;
    uint256 private locked = 1;

    event InventoryFunded(uint256 amount);
    event TokensPurchased(address indexed buyer, uint256 usdtPaid, uint256 tokensReceived);

    modifier nonReentrant() {
        require(locked == 1, "Reentrant call");
        locked = 2;
        _;
        locked = 1;
    }

    modifier onlyTreasury() {
        require(msg.sender == treasury, "Not treasury");
        _;
    }

    constructor(address tokenAddress, address usdtAddress, address treasuryAddress) {
        require(tokenAddress != address(0) && usdtAddress != address(0), "Zero token");
        require(treasuryAddress != address(0), "Zero treasury");
        token = IERC20BTSProSale(tokenAddress);
        usdt = IERC20BTSProSale(usdtAddress);
        treasury = treasuryAddress;
    }

    /// @notice Treasury must first approve this contract to spend the BTSPro amount.
    function fundSale(uint256 amount) external onlyTreasury {
        require(amount > 0 && totalSold + totalFunded() + amount <= SALE_CAP, "Sale cap exceeded");
        require(token.transferFrom(treasury, address(this), amount), "Token funding failed");
        emit InventoryFunded(amount);
    }

    function totalFunded() public view returns (uint256) {
        return token.balanceOf(address(this));
    }

    /// @notice Buyer approves USDT first, then pays at least 1 USDT.
    /// @dev Assumes USDT has 18 decimals, as on BNB Smart Chain's canonical USDT contract.
    function buy(uint256 usdtAmount) external nonReentrant {
        require(usdtAmount >= MIN_PURCHASE, "Minimum is 1 USDT");
        require(totalSold + usdtAmount <= SALE_CAP, "Sale cap reached");
        require(token.balanceOf(address(this)) >= usdtAmount, "Insufficient sale inventory");

        require(usdt.transferFrom(msg.sender, treasury, usdtAmount), "USDT payment failed");
        require(token.transfer(msg.sender, usdtAmount), "Token delivery failed");

        totalSold += usdtAmount;
        emit TokensPurchased(msg.sender, usdtAmount, usdtAmount);
    }
}
