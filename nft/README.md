# Payman NFT — launch preparation

This folder contains a separate ERC-721 mint contract. It does not alter the existing Payman application.

## Collection rules
- Name: Payman NFT (PAYMAN)
- Maximum supply: 100
- Public mint price: 0.05 ETH per token
- Maximum primary-sale proceeds before gas: 5 ETH if all 100 tokens sell
- One token per mint transaction
- Proceeds can be withdrawn only by the contract owner

## Metadata format
The IPFS metadata directory must contain the final files 1.json through 100.json and their referenced artwork files. Set NFT_BASE_URI to the directory URI ending in a slash, for example ipfs://YOUR_METADATA_DIRECTORY_CID/. The contract returns 1.json, 2.json, etc. as token metadata paths.

Each JSON file must follow the ERC-721 metadata shape, including at minimum:
```json
{
  "name": "Payman NFT #1",
  "description": "A digital collectible from the Payman NFT collection.",
  "image": "ipfs://YOUR_IMAGE_CID/1.png",
  "attributes": []
}
```
Replace all example values with the final artwork and approved collection text before upload.

## Launch gates
1. Produce and review all 100 final artworks. Do not treat placeholders or promotional mockups as collection assets.
2. Create and validate 100 matching JSON metadata files.
3. Upload artwork and metadata to IPFS and independently verify every URI.
4. Install dependencies, run npm test and npm run compile.
5. Deploy to Sepolia first. Verify the contract, minting, metadata display, supply cap, and withdrawal.
6. Have the contract independently reviewed before any mainnet deployment.
7. Only after all checks pass, decide whether to deploy a separately reviewed copy to Ethereum mainnet.

## Local setup
```bash
cd nft
npm install
cp .env.example .env
```

Fill in the Sepolia RPC URL and a dedicated deployer key in the local .env file. Never put a private key or recovery phrase in GitHub, chat, screenshots, or a frontend.

```bash
npm run compile
npm test
npm run deploy:sepolia
```

The deploy script refuses to deploy without an IPFS metadata URI. This prevents publishing a collection with missing or placeholder metadata.

## Current status
Prepared in a separate Git branch for review. Not deployed. No NFTs have been minted or listed for sale. A wallet owner must personally approve and pay deployment gas. This repository does not contain proof of any sale. Contract tests and compilation must be run in a real Node.js environment before deployment.
