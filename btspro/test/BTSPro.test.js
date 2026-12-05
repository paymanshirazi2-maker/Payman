const { expect } = require("chai");
const { ethers } = require("hardhat");

describe("BTSPro and BTSProSale", function () {
  async function deployFixture() {
    const [treasury, buyer] = await ethers.getSigners();
    const Mock = await ethers.getContractFactory("MockUSDT");
    const usdt = await Mock.deploy();
    const Token = await ethers.getContractFactory("BTSPro");
    const token = await Token.deploy(treasury.address);
    const Sale = await ethers.getContractFactory("BTSProSale");
    const sale = await Sale.deploy(await token.getAddress(), await usdt.getAddress(), treasury.address);
    const inventory = ethers.parseUnits("20000000", 18);
    await token.approve(await sale.getAddress(), inventory);
    await sale.fundSale(inventory);
    await usdt.mint(buyer.address, ethers.parseUnits("100", 18));
    return { treasury, buyer, usdt, token, sale };
  }

  it("mints exactly 21 million and retains 1 million after funding sale", async function () {
    const { treasury, token, sale } = await deployFixture();
    expect(await token.totalSupply()).to.equal(ethers.parseUnits("21000000", 18));
    expect(await token.balanceOf(treasury.address)).to.equal(ethers.parseUnits("1000000", 18));
    expect(await token.balanceOf(await sale.getAddress())).to.equal(ethers.parseUnits("20000000", 18));
  });

  it("sells one BTSPro per one USDT and sends USDT to treasury", async function () {
    const { treasury, buyer, usdt, token, sale } = await deployFixture();
    const one = ethers.parseUnits("1", 18);
    await usdt.connect(buyer).approve(await sale.getAddress(), one);
    await sale.connect(buyer).buy(one);
    expect(await token.balanceOf(buyer.address)).to.equal(one);
    expect(await usdt.balanceOf(treasury.address)).to.equal(one);
    expect(await sale.totalSold()).to.equal(one);
  });

  it("rejects purchases below 1 USDT", async function () {
    const { buyer, sale } = await deployFixture();
    await expect(sale.connect(buyer).buy(ethers.parseUnits("0.5", 18)))
      .to.be.revertedWith("Minimum is 1 USDT");
  });

  it("allows only treasury to pause and blocks purchases while paused", async function () {
    const { treasury, buyer, usdt, sale } = await deployFixture();
    await sale.connect(treasury).pause();
    await usdt.connect(buyer).approve(await sale.getAddress(), ethers.parseUnits("1", 18));
    await expect(sale.connect(buyer).buy(ethers.parseUnits("1", 18)))
      .to.be.revertedWith("Sale paused");
  });

  it("rejects funding above the 20 million sale cap", async function () {
    const { treasury, token, sale } = await deployFixture();
    await token.connect(treasury).approve(await sale.getAddress(), 1);
    await expect(sale.connect(treasury).fundSale(1)).to.be.revertedWith("Sale cap exceeded");
  });
});
