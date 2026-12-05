# BTSPro (BEP-20)

## Intended configuration
- Token: BTSPro (symbol: BTSPro)
- Chain: BNB Smart Chain
- Fixed supply: 21,000,000 BTSPro
- Initial holder/treasury: wallet supplied by the project owner
- Retained by treasury after sale funding: 1,000,000 BTSPro
- Sale inventory: 20,000,000 BTSPro
- Intended sale price: 1 USDT for 1 BTSPro
- Minimum purchase: 1 USDT
- No mint function; supply cannot be increased.

## Important status
The source code is not a deployed token. No token exists on-chain until the deployment transaction is signed and confirmed. The sale contract is not an exchange listing and does not guarantee a market price or liquidity. Do not advertise the token as live or accept payments until deployment, verification, and end-to-end testing are complete.

## Contracts
- `contracts/BTSPro.sol`: fixed-supply ERC-20/BEP-20-compatible token.
- `contracts/BTSProSale.sol`: fixed-price USDT sale. It transfers USDT directly to the treasury and sends BTSPro to the buyer.

The sale contract assumes the selected USDT contract uses 18 decimals. Confirm the official token contract address and decimals for the chosen chain before deployment. Never use a token address copied from an unverified source.

## Deployment (operator must sign locally)
1. Install Node.js 20+.
2. Run `npm install`.
3. Create a local `.env` file (never commit it) with:
   - `PRIVATE_KEY=` your wallet private key (keep it only on your own device)
   - `TREASURY_ADDRESS=0x2cfa7d8b09b311fa0a9fa9911c15f7773fc75b87`
   - `USDT_ADDRESS=` verified USDT contract for the selected network
   - Optional `BSC_RPC_URL=`, `BSC_TESTNET_RPC_URL=`, `BSCSCAN_API_KEY=`
4. First deploy and test on BSC testnet using testnet BNB and the correct testnet USDT contract:
   `npm run deploy:testnet`
5. Review the printed token and sale addresses and test purchases/refunds/edge cases on testnet. The current sale is a direct sale contract and has no refund function.
6. Only after independent review, set the verified BSC mainnet USDT contract address and deploy:
   `npm run deploy:bsc`
7. Verify both contracts on BscScan and test a small purchase before public launch.

The deployment script deploys the token to the configured treasury, deploys the sale contract, approves exactly 20,000,000 tokens, and funds the sale contract. It checks that 1,000,000 tokens remain in the treasury and 20,000,000 are in sale inventory.

## Security and commercial notes
- Have the contracts independently audited before accepting public funds.
- The sale contract has no pause, refund, or owner withdrawal function. A buyer's USDT is transferred directly to the treasury and cannot be refunded by this contract.
- A fixed sale rate is not a guaranteed secondary-market price. A market price of $1 requires sufficient liquidity and market demand.
- Confirm legal, tax, consumer-protection, and offering requirements in every target jurisdiction.
- Never share a seed phrase or private key with anyone or commit `.env` to Git.
