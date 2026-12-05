const hre = require("hardhat");

async function main() {
  const [deployer] = await hre.ethers.getSigners();
  if (!deployer) throw new Error("DEPLOYER_PRIVATE_KEY is missing.");
  const initialBaseURI = process.env.NFT_BASE_URI || "";
  if (!initialBaseURI.startsWith("ipfs://")) {
    throw new Error("Set NFT_BASE_URI to the final ipfs:// metadata directory before deployment.");
  }

  const Factory = await hre.ethers.getContractFactory("PaymanNFT");
  const contract = await Factory.deploy(deployer.address, initialBaseURI);
  await contract.waitForDeployment();

  console.log("Network:", hre.network.name);
  console.log("Deployer:", deployer.address);
  console.log("Contract:", await contract.getAddress());
  console.log("Base URI:", initialBaseURI);
  console.log("Do not announce minting until the contract is verified and metadata is checked.");
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
