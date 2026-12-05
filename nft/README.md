# Payman NFT — launch preparation

This folder contains a separate ERC-721 mint contract. It does not alter the existing Payman application.

## Collection rules
- Name: Payman NFT (PAYMAN)
- Maximum supply: 100
- Public mint price: 0.05 ETH per token
- Total possible primary-sale proceeds before gas: 5 ETH
- One token per mint transaction
- Proceeds can be withdrawn only by the contract owner

## Important launch gates
1. Create and review the final 100 artworks.
2. Upload each image and its matching JSON metadata to IPFS. The metadata directory must contain `1.json` through `100.json`.
3. Set the final immutable-in-practice IPFS directory URI as `NFT_BASE_URI`.
4. Install dependencies and run `npm test` and `npm run compile`.
5. Deploy to Sepolia first. Verify the contract and test minting, metadata display, and withdrawal.
6. Only after all checks pass, decide whether to deploy a separately reviewed copy to Ethereum mainnet.

## Local setup
```bash
cd nft
npm install
cp .env.example .env
```

Fill in the Sepolia RPC URL and a dedicated deployer key in the local `.env` file. Never put a private key in GitHub, chat, screenshots, or a frontend.

```bash
npm run compile
npm test
npm run deploy:sepolia
```

The deploy script deliberately refuses to deploy without an IPFS metadata URI. This prevents publishing a collection with missing or placeholder metadata.

## Current status
Prepared in a separate Git branch. Not deployed. No NFTs have been minted or listed for sale. A wallet owner must personally approve and pay deployment gas. This repository does not contain proof of any sale.
