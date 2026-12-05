// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @title BTSProSale
/// @notice Fixed-price BNB Smart Chain sale: 1 BTSPro for 1 USDT (18 decimals).
interface IERC20BTSProSale {
    function balanceOf(address account) external view returns (uint256);
    function transfer(address to, uint256 amount) external returns (bool);
    function transferFrom(address from, address to, uint256 amount) external returns (bool);
    function decimals() external view returns (uint8);
}

contract BTSProSale {
    uint256 public constant TOKEN_UNIT = 1e18;
    uint256 public constant MIN_PURCHASE = 1e18;
    uint256 public constant SALE_CAP = 20_000_000 * 1e18;

    IERC20BTSProSale public immutable token;
    IERC20BTSProSale public immutable usdt;
    address public immutable treasury;

    uint256 public totalSold;
    uint256 private locked = 1;
    bool public paused;

    event InventoryFunded(uint256 amount);
    event TokensPurchased(address indexed buyer, uint256 usdtPaid, uint256 tokensReceived);
    event SalePaused(address indexed account);
    event SaleUnpaused(address indexed account);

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
        require(token.decimals() == 18, "Token must use 18 decimals");
        require(usdt.decimals() == 18, "BSC USDT must use 18 decimals");
    }

    function pause() external onlyTreasury {
        require(!paused, "Already paused");
        paused = true;
        emit SalePaused(msg.sender);
    }

    function unpause() external onlyTreasury {
        require(paused, "Not paused");
        paused = false;
        emit SaleUnpaused(msg.sender);
    }

    /// @notice Treasury approves BTSPro first, then funds the sale inventory.
    function fundSale(uint256 amount) external onlyTreasury {
        require(amount > 0, "Zero amount");
        require(totalSold + totalFunded() + amount <= SALE_CAP, "Sale cap exceeded");
        _safeTransferFrom(token, treasury, address(this), amount);
        emit InventoryFunded(amount);
    }

    function totalFunded() public view returns (uint256) {
        return token.balanceOf(address(this));
    }

    /// @notice Buyer approves USDT first, then pays at least 1 USDT.
    function buy(uint256 usdtAmount) external nonReentrant {
        require(!paused, "Sale paused");
        require(usdtAmount >= MIN_PURCHASE, "Minimum is 1 USDT");
        require(totalSold + usdtAmount <= SALE_CAP, "Sale cap reached");
        require(token.balanceOf(address(this)) >= usdtAmount, "Insufficient sale inventory");

        _safeTransferFrom(usdt, msg.sender, treasury, usdtAmount);
        _safeTransfer(token, msg.sender, usdtAmount);

        totalSold += usdtAmount;
        emit TokensPurchased(msg.sender, usdtAmount, usdtAmount);
    }

    function _safeTransfer(IERC20BTSProSale asset, address to, uint256 amount) private {
        (bool success, bytes memory data) = address(asset).call(
            abi.encodeWithSelector(asset.transfer.selector, to, amount)
        );
        require(success && (data.length == 0 || abi.decode(data, (bool))), "Token transfer failed");
    }

    function _safeTransferFrom(IERC20BTSProSale asset, address from, address to, uint256 amount) private {
        (bool success, bytes memory data) = address(asset).call(
            abi.encodeWithSelector(asset.transferFrom.selector, from, to, amount)
        );
        require(success && (data.length == 0 || abi.decode(data, (bool))), "Token transferFrom failed");
    }
}
