const { expect } = require("chai");
const { ethers } = require("hardhat");

describe("PaymanNFT", function () {
  async function deploy() {
    const [owner, buyer, other] = await ethers.getSigners();
    const Factory = await ethers.getContractFactory("PaymanNFT");
    const nft = await Factory.deploy(owner.address, "ipfs://metadata/");
    await nft.waitForDeployment();
    return { nft, owner, buyer, other };
  }

  it("mints at exactly 0.05 ETH and returns the matching JSON metadata URI", async function () {
    const { nft, buyer } = await deploy();
    await nft.connect(buyer).mint({ value: ethers.parseEther("0.05") });
    expect(await nft.ownerOf(1)).to.equal(buyer.address);
    expect(await nft.tokenURI(1)).to.equal("ipfs://metadata/1.json");
    expect(await nft.nextTokenId()).to.equal(2);
  });

  it("rejects incorrect payment", async function () {
    const { nft, buyer } = await deploy();
    await expect(nft.connect(buyer).mint({ value: 1 }))
      .to.be.revertedWithCustomError(nft, "IncorrectPayment");
  });

  it("caps supply at 100", async function () {
    const { nft, buyer } = await deploy();
    for (let i = 0; i < 100; i++) {
      await nft.connect(buyer).mint({ value: ethers.parseEther("0.05") });
    }
    await expect(nft.connect(buyer).mint({ value: ethers.parseEther("0.05") }))
      .to.be.revertedWithCustomError(nft, "SoldOut");
  });

  it("restricts withdrawal to owner and transfers proceeds to the chosen recipient", async function () {
    const { nft, buyer, other } = await deploy();
    await nft.connect(buyer).mint({ value: ethers.parseEther("0.05") });
    await expect(nft.connect(other).withdraw(other.address)).to.be.reverted;
    const before = await ethers.provider.getBalance(other.address);
    await nft.withdraw(other.address);
    expect(await ethers.provider.getBalance(other.address)).to.equal(before + ethers.parseEther("0.05"));
  });

  it("rejects a zero withdrawal recipient", async function () {
    const { nft, buyer } = await deploy();
    await nft.connect(buyer).mint({ value: ethers.parseEther("0.05") });
    await expect(nft.withdraw(ethers.ZeroAddress))
      .to.be.revertedWithCustomError(nft, "InvalidRecipient");
  });

  it("rejects metadata queries for tokens that have not been minted", async function () {
    const { nft } = await deploy();
    await expect(nft.tokenURI(1)).to.be.reverted;
  });
});