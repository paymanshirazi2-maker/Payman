const { ethers } = require("hardhat");

async function main() {
  const [deployer] = await ethers.getSigners();
  if (!deployer) throw new Error("PRIVATE_KEY is missing");
  const signerAddress = await deployer.getAddress();
  const treasury = process.env.TREASURY_ADDRESS;
  if (!treasury || !ethers.isAddress(treasury)) throw new Error("Set TREASURY_ADDRESS to the new treasury wallet address");
  if (signerAddress.toLowerCase() !== treasury.toLowerCase()) throw new Error("Connected signer must be the configured TREASURY_ADDRESS");

  const usdtAddress = process.env.USDT_ADDRESS;
  if (!usdtAddress || !ethers.isAddress(usdtAddress)) throw new Error("Set USDT_ADDRESS to the verified USDT contract for the selected network");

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
    network: (await ethers.provider.getNetwork()).chainId.toString(),
    deployerAndTreasury: treasury, tokenAddress, saleAddress, usdtAddress,
    totalSupply: "21000000",
    retainedByTreasury: ethers.formatUnits(retained, 18),
    saleInventory: ethers.formatUnits(saleInventory, 18),
    price: "1 USDT per 1 BTSPro", minimumPurchase: "1 USDT"
  }, null, 2));
}
main().catch((error) => { console.error(error); process.exitCode = 1; });
