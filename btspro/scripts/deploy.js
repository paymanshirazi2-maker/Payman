const { ethers } = require("hardhat");

async function main() {
  const [deployer] = await ethers.getSigners();
  if (!deployer) throw new Error("PRIVATE_KEY is missing");
  const network = await ethers.provider.getNetwork();
  if (network.chainId !== 56n) throw new Error(`Wrong network: expected BNB Smart Chain (56), got ${network.chainId}`);

  const signerAddress = await deployer.getAddress();
  const treasury = process.env.TREASURY_ADDRESS || "0x3144ab6a14cae3f7be60951f39fdf0d5fe9d0868";
  if (!ethers.isAddress(treasury)) throw new Error("Invalid TREASURY_ADDRESS");
  if (signerAddress.toLowerCase() !== treasury.toLowerCase()) throw new Error("Connected signer must be the configured treasury wallet");

  const usdtAddress = process.env.USDT_ADDRESS || "0x55d398326f99059fF775485246999027B3197955";
  if (!ethers.isAddress(usdtAddress)) throw new Error("Invalid USDT_ADDRESS");

  const usdtCode = await ethers.provider.getCode(usdtAddress);
  if (usdtCode === "0x") throw new Error("USDT_ADDRESS has no contract code on BNB Smart Chain");

  const Token = await ethers.getContractFactory("BTSPro");
  const token = await Token.deploy(treasury);
  await token.waitForDeployment();
  const tokenAddress = await token.getAddress();

  const Sale = await ethers.getContractFactory("BTSProSale");
  const sale = await Sale.deploy(tokenAddress, usdtAddress, treasury);
  await sale.waitForDeployment();
  const saleAddress = await sale.getAddress();

  const inventory = ethers.parseUnits("20000000", 18);
  const approval = await token.approve(saleAddress, inventory);
  await approval.wait();
  const funding = await sale.fundSale(inventory);
  await funding.wait();

  const retained = await token.balanceOf(treasury);
  const saleInventory = await token.balanceOf(saleAddress);
  if (retained !== ethers.parseUnits("1000000", 18)) throw new Error("Retained balance check failed");
  if (saleInventory !== inventory) throw new Error("Sale inventory check failed");

  console.log(JSON.stringify({
    network: network.chainId.toString(),
    deployerAndTreasury: treasury, tokenAddress, saleAddress, usdtAddress,
    totalSupply: "21000000",
    retainedByTreasury: ethers.formatUnits(retained, 18),
    saleInventory: ethers.formatUnits(saleInventory, 18),
    price: "1 USDT per 1 BTSPro", minimumPurchase: "1 USDT",
    status: "DEPLOYED - verify contracts and complete end-to-end review before public sale"
  }, null, 2));
}
main().catch((error) => { console.error(error); process.exitCode = 1; });
