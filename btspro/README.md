# BTSPro (BEP-20)

## Intended configuration
- Network: BNB Smart Chain mainnet (chain ID 56)
- Gas asset: BNB
- Token: BTSPro (symbol: BTSPro), 18 decimals
- Fixed supply: 21,000,000 BTSPro
- Treasury: `0x3144ab6a14cae3f7be60951f39fdf0d5fe9d0868`
- Treasury allocation: 1,000,000 BTSPro
- Sale inventory: 20,000,000 BTSPro
- Intended sale rate: 1 USDT for 1 BTSPro
- Minimum purchase: 1 USDT
- BNB Smart Chain USDT (Binance-Peg BSC-USD): `0x55d398326f99059fF775485246999027B3197955` (18 decimals)

## Live status
The website is published, but **the token and sale contracts have not been deployed**. No sale is active and no payment should be accepted. A displayed target rate is not a guaranteed market price or exchange listing.

## Contracts
- `contracts/BTSPro.sol`: fixed supply; all 21 million tokens are initially assigned to the treasury.
- `contracts/BTSProSale.sol`: 1:1 fixed-rate sale; USDT is transferred directly to the treasury and BTSPro is delivered to the buyer. Treasury can pause and unpause sales.

The sale constructor checks that both tokens report 18 decimals. The configured BSC USDT address is Binance-Peg BSC-USD, not an issuer-native Tether deployment. Verify the address and token metadata directly on BscScan/on-chain before deployment.

## Deployment requirements
Deployment is not possible from the static website or GitHub Pages. It requires a local signer controlled by the treasury, BNB for gas, and an explicit wallet signature.

1. Use Node.js 20+ and run `npm install`.
2. Create a local `.env` file (never commit it) containing:
   - `PRIVATE_KEY=` private key kept only on your own device; never send it in chat.
   - `TREASURY_ADDRESS=0x3144ab6a14cae3f7be60951f39fdf0d5fe9d0868`
   - `USDT_ADDRESS=0x55d398326f99059fF775485246999027B3197955`
   - Optional `BSC_RPC_URL=` and `BSCSCAN_API_KEY=`
3. Ensure the signer address exactly matches the treasury address and the wallet holds enough BNB for deployment and funding transactions.
4. Run `npm test` and `npm run compile` locally before any deployment.
5. Obtain an independent smart-contract security review. Unit tests are not an audit.
6. Only after review, deploy on BNB Smart Chain mainnet with `npm run deploy:bsc`, verify both contracts on BscScan, and conduct a controlled end-to-end purchase before public launch.

## Important limitations
- The sale contract has no refund mechanism. USDT paid is sent directly to the treasury; the contract cannot refund buyers.
- Treasury private-key loss or compromise can cause irreversible loss of control.
- A 1 USDT sale rate does not guarantee a 1 USD market value. Secondary-market liquidity and demand are separate.
- Check applicable legal, tax, consumer-protection, and token-offering rules before offering tokens publicly.
- Never share a seed phrase or private key, and never commit `.env` to Git.
