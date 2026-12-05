# BTSPro (BEP-20)

## Intended configuration
- Token: BTSPro (symbol: BTSPro)
- Chain: BNB Smart Chain
- Fixed supply: 21,000,000 BTSPro
- Initial holder/treasury: `0x3144ab6a14cae3f7be60951f39fdf0d5fe9d0868`
- Retained by treasury after sale funding: 1,000,000 BTSPro
- Sale inventory: 20,000,000 BTSPro
- Intended sale price: 1 USDT for 1 BTSPro
- Minimum purchase: 1 USDT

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
   - `PRIVATE_KEY=` the private key for the treasury wallet above (keep it only on your own device; never send it in chat)
   - `TREASURY_ADDRESS=0x3144ab6a14cae3f7be60951f39fdf0d5fe9d0868`
   - `USDT_ADDRESS=` verified USDT contract for the selected network
   - Optional `BSC_RPC_URL=`, `BSC_TESTNET_RPC_URL=`, `BSCSCAN_API_KEY=`
4. The deployment script checks that the signing wallet exactly matches the configured treasury address.
5. First deploy and test on BSC testnet using testnet BNB and the correct testnet USDT contract: `npm run deploy:testnet`.
6. Review the printed token and sale addresses and test purchases and edge cases on testnet. The current sale contract has no refund function.
7. Only after independent security review, set the verified BSC mainnet USDT contract address and deploy: `npm run deploy:bsc`.
8. Verify both contracts on BscScan and test a small purchase before public launch.

The deployment script deploys the token to the configured treasury, deploys the sale contract, approves exactly 20,000,000 tokens, and funds the sale contract. It checks that 1,000,000 tokens remain in the treasury and 20,000,000 are in sale inventory.

## Security and commercial notes
- Have the contracts independently audited before accepting public funds.
- The sale contract has no pause, refund, or owner withdrawal function. A buyer's USDT is transferred directly to the treasury and cannot be refunded by this contract.
- A fixed sale rate is not a guaranteed secondary-market price. A market price of $1 requires sufficient liquidity and market demand.
- Confirm legal, tax, consumer-protection, and offering requirements in every target jurisdiction.
- Never share a seed phrase or private key with anyone or commit `.env` to Git.
