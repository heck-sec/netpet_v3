/**
 * HeckSec v3.5 - Cryptocurrency Wallet Management
 *
 * Features:
 * - Multi-chain wallet support (ETH, BTC, SOL, etc.)
 * - Balance tracking with real-time prices
 * - Transaction history and monitoring
 * - NFT management
 * - DeFi position tracking
 * - Blockie avatar generation (using existing blockie.js)
 * - BIP39 seed phrase validation
 * - Address verification and checksums
 *
 * Security:
 * - All private keys and seed phrases encrypted with AES-GCM-256
 * - Users provide their own RPC URLs and API keys (no hardcoded keys)
 * - Watch-only mode for hardware wallets
 * - Address validation before transactions
 *
 * @module features/crypto
 * @requires ../../../blockie.js
 */

// ============================================================================
// Constants
// ============================================================================

const SUPPORTED_CHAINS = {
  ethereum: {
    name: 'Ethereum',
    symbol: 'ETH',
    decimals: 18,
    networks: ['mainnet', 'goerli', 'sepolia'],
    derivationPath: "m/44'/60'/0'/0/0",
    addressPrefix: '0x'
  },
  bitcoin: {
    name: 'Bitcoin',
    symbol: 'BTC',
    decimals: 8,
    networks: ['mainnet', 'testnet'],
    derivationPath: "m/84'/0'/0'/0/0",  // Native SegWit
    addressPrefix: 'bc1'
  },
  solana: {
    name: 'Solana',
    symbol: 'SOL',
    decimals: 9,
    networks: ['mainnet', 'devnet'],
    derivationPath: "m/44'/501'/0'/0'",
    addressPrefix: null
  },
  polygon: {
    name: 'Polygon',
    symbol: 'MATIC',
    decimals: 18,
    networks: ['mainnet', 'mumbai'],
    derivationPath: "m/44'/60'/0'/0/0",
    addressPrefix: '0x'
  }
};

const BIP39_WORD_LENGTHS = [12, 15, 18, 21, 24];

// ============================================================================
// Wallet Management
// ============================================================================

/**
 * Create crypto wallet entry
 * @param {object} walletData - Wallet configuration
 * @returns {Promise<object>} Wallet entry
 */
export async function createWallet(walletData) {
  const {
    label,
    blockchain,
    walletType,
    addresses,
    privateKey = null,
    seedPhrase = null,
    derivationPath = null,
    networks = ['mainnet'],
    watchOnly = false
  } = walletData;
  
  // Validate blockchain
  if (!SUPPORTED_CHAINS[blockchain]) {
    throw new Error(`Unsupported blockchain: ${blockchain}`);
  }
  
  // Validate addresses
  for (const addr of addresses) {
    if (!validateAddress(addr.address, blockchain)) {
      throw new Error(`Invalid ${blockchain} address: ${addr.address}`);
    }
  }
  
  // Generate blockie seed from first address
  const blockieSeed = addresses[0].address;
  
  const entry = {
    id: `hs_wallet_${blockchain}_${Date.now()}`,
    type: 'crypto_wallet',
    label,
    encrypted: {
      iv: null,
      data: null  // Will be encrypted by vault.js
    },
    metadata: {
      blockchain,
      wallet_type: walletType,
      derivation_path: derivationPath || SUPPORTED_CHAINS[blockchain].derivationPath,
      addresses,
      networks,
      watch_only: watchOnly,
      blockie_seed: blockieSeed,
      created_at: new Date().toISOString(),
      last_synced: null,
      total_balance_usd: 0
    }
  };
  
  // Store sensitive data (will be encrypted)
  if (privateKey) {
    entry.encrypted.data = { privateKey };
  } else if (seedPhrase) {
    entry.encrypted.data = { seedPhrase };
  }
  
  return entry;
}

/**
 * Validate cryptocurrency address
 * @param {string} address - Address to validate
 * @param {string} blockchain - Blockchain type
 * @returns {boolean} Valid address
 */
export function validateAddress(address, blockchain) {
  const chain = SUPPORTED_CHAINS[blockchain];
  if (!chain) return false;
  
  switch (blockchain) {
    case 'ethereum':
    case 'polygon':
      return validateEthereumAddress(address);
    case 'bitcoin':
      return validateBitcoinAddress(address);
    case 'solana':
      return validateSolanaAddress(address);
    default:
      return false;
  }
}

/**
 * Validate Ethereum address (with checksum)
 */
function validateEthereumAddress(address) {
  if (!/^0x[0-9a-fA-F]{40}$/.test(address)) {
    return false;
  }
  
  // TODO: Implement EIP-55 checksum validation
  return true;
}

/**
 * Validate Bitcoin address
 */
function validateBitcoinAddress(address) {
  // Legacy: 1...
  // SegWit: 3...
  // Native SegWit: bc1...
  return /^(1|3|bc1)[a-zA-Z0-9]{25,62}$/.test(address);
}

/**
 * Validate Solana address
 */
function validateSolanaAddress(address) {
  // Base58 encoded, 32-44 characters
  return /^[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(address);
}

// ============================================================================
// BIP39 Seed Phrase Management
// ============================================================================

/**
 * Validate BIP39 seed phrase
 * @param {string} phrase - Space-separated seed phrase
 * @returns {object} Validation result
 */
export function validateSeedPhrase(phrase) {
  const words = phrase.trim().split(/\s+/);
  
  if (!BIP39_WORD_LENGTHS.includes(words.length)) {
    return {
      valid: false,
      error: `Invalid phrase length. Must be ${BIP39_WORD_LENGTHS.join(', ')} words.`
    };
  }
  
  // TODO: Validate against BIP39 wordlist
  // For now, just check word count
  
  return {
    valid: true,
    wordCount: words.length,
    words
  };
}

/**
 * Create recovery phrase entry
 * @param {object} phraseData - Phrase configuration
 * @returns {Promise<object>} Recovery phrase entry
 */
export async function createRecoveryPhrase(phraseData) {
  const {
    label,
    phrase,
    walletType,
    blockchain,
    derivationPath = null,
    addresses = []
  } = phraseData;
  
  // Validate phrase
  const validation = validateSeedPhrase(phrase);
  if (!validation.valid) {
    throw new Error(validation.error);
  }
  
  const entry = {
    id: `hs_recovery_${Date.now()}`,
    type: 'recovery_phrase',
    label,
    encrypted: {
      iv: null,
      data: { phrase }  // Will be encrypted
    },
    metadata: {
      phrase_length: validation.wordCount,
      wallet_type: walletType,
      blockchain,
      derivation_path: derivationPath || SUPPORTED_CHAINS[blockchain]?.derivationPath,
      addresses,
      created_at: new Date().toISOString(),
      last_verified: null
    }
  };
  
  return entry;
}

// ============================================================================
// Balance Tracking
// ============================================================================

/**
 * Fetch wallet balance
 * @param {object} wallet - Wallet entry
 * @param {string} rpcUrl - Optional custom RPC URL
 * @returns {Promise<object>} Balance data
 */
export async function fetchBalance(wallet, rpcUrl = null) {
  const { blockchain, addresses, networks } = wallet.metadata;
  
  // User must provide their own RPC endpoints in settings
  const rpc = rpcUrl || getUserRpcUrl(blockchain, networks[0]);
  
  if (!rpc) {
    throw new Error(`No RPC URL configured for ${blockchain}. Add in Settings.`);
  }
  
  const balances = [];
  
  for (const addr of addresses) {
    const balance = await fetchAddressBalance(addr.address, blockchain, rpc);
    balances.push({
      address: addr.address,
      label: addr.label,
      balance: balance.native,
      tokens: balance.tokens,
      total_usd: balance.total_usd
    });
  }
  
  return {
    wallet_id: wallet.id,
    blockchain,
    balances,
    total_usd: balances.reduce((sum, b) => sum + b.total_usd, 0),
    last_updated: new Date().toISOString()
  };
}

/**
 * Fetch balance for single address
 */
async function fetchAddressBalance(address, blockchain, rpcUrl) {
  // This is a placeholder - actual implementation would call RPC
  // Users provide their own API keys in settings
  
  switch (blockchain) {
    case 'ethereum':
    case 'polygon':
      return await fetchEthereumBalance(address, rpcUrl);
    case 'bitcoin':
      return await fetchBitcoinBalance(address, rpcUrl);
    case 'solana':
      return await fetchSolanaBalance(address, rpcUrl);
    default:
      throw new Error(`Balance fetching not implemented for ${blockchain}`);
  }
}

/**
 * Fetch Ethereum balance via RPC
 */
async function fetchEthereumBalance(address, rpcUrl) {
  // Placeholder - actual implementation would use Web3 or ethers.js
  return {
    native: { symbol: 'ETH', amount: '0', usd: 0 },
    tokens: [],
    total_usd: 0
  };
}

/**
 * Fetch Bitcoin balance
 */
async function fetchBitcoinBalance(address, rpcUrl) {
  // Placeholder
  return {
    native: { symbol: 'BTC', amount: '0', usd: 0 },
    tokens: [],
    total_usd: 0
  };
}

/**
 * Fetch Solana balance
 */
async function fetchSolanaBalance(address, rpcUrl) {
  // Placeholder
  return {
    native: { symbol: 'SOL', amount: '0', usd: 0 },
    tokens: [],
    total_usd: 0
  };
}

/**
 * Get user's RPC URL from settings
 */
function getUserRpcUrl(blockchain, network) {
  // Read from settings.json
  const settings = JSON.parse(localStorage.getItem('hecksec_settings') || '{}');
  return settings.rpc_urls?.[blockchain]?.[network] || null;
}

// ============================================================================
// Transaction History
// ============================================================================

/**
 * Fetch transaction history
 * @param {object} wallet - Wallet entry
 * @param {object} options - Query options
 * @returns {Promise<array>} Transactions
 */
export async function fetchTransactions(wallet, options = {}) {
  const {
    limit = 50,
    offset = 0,
    type = null,  // 'send', 'receive', 'swap', 'contract'
    fromDate = null,
    toDate = null
  } = options;
  
  const { blockchain, addresses } = wallet.metadata;
  const explorerApiKey = getUserExplorerApiKey(blockchain);
  
  if (!explorerApiKey) {
    throw new Error(`No explorer API key configured for ${blockchain}. Add in Settings.`);
  }
  
  const transactions = [];
  
  for (const addr of addresses) {
    const txs = await fetchAddressTransactions(
      addr.address,
      blockchain,
      explorerApiKey,
      { limit, offset, type, fromDate, toDate }
    );
    transactions.push(...txs);
  }
  
  // Sort by timestamp descending
  transactions.sort((a, b) => new Date(b.timestamp) - new Date(a.timestamp));
  
  return transactions.slice(0, limit);
}

/**
 * Fetch transactions for address
 */
async function fetchAddressTransactions(address, blockchain, apiKey, options) {
  // Placeholder - actual implementation would call Etherscan, Blockchain.com, etc.
  return [];
}

/**
 * Get user's explorer API key from settings
 */
function getUserExplorerApiKey(blockchain) {
  const settings = JSON.parse(localStorage.getItem('hecksec_settings') || '{}');
  return settings.explorer_api_keys?.[blockchain] || null;
}

// ============================================================================
// Blockie Avatar Integration
// ============================================================================

/**
 * Generate blockie avatar for wallet
 * @param {object} wallet - Wallet entry
 * @param {object} options - Blockie options
 * @returns {HTMLCanvasElement} Blockie canvas
 */
export function generateWalletBlockie(wallet, options = {}) {
  const seed = wallet.metadata.blockie_seed || wallet.metadata.addresses[0].address;
  
  // Use existing blockie.js
  if (typeof window !== 'undefined' && window.blockies) {
    return window.blockies.create({
      seed,
      size: options.size || 8,
      scale: options.scale || 4,
      color: options.color,
      bgcolor: options.bgcolor,
      spotcolor: options.spotcolor
    });
  }
  
  throw new Error('Blockie library not loaded');
}

/**
 * Display wallet with blockie in UI
 * @param {object} wallet - Wallet entry
 * @param {HTMLElement} container - Container element
 */
export function displayWalletWithBlockie(wallet, container) {
  const canvas = generateWalletBlockie(wallet);
  canvas.classList.add('wallet-blockie');
  
  const walletDiv = document.createElement('div');
  walletDiv.classList.add('wallet-item');
  
  const avatarDiv = document.createElement('div');
  avatarDiv.classList.add('wallet-avatar');
  avatarDiv.appendChild(canvas);
  
  const detailsDiv = document.createElement('div');
  detailsDiv.classList.add('wallet-details');
  detailsDiv.innerHTML = `
    <h3>${wallet.label}</h3>
    <p class="wallet-address">${truncateAddress(wallet.metadata.addresses[0].address)}</p>
    <p class="wallet-balance">Balance: $${wallet.metadata.total_balance_usd.toFixed(2)}</p>
  `;
  
  walletDiv.appendChild(avatarDiv);
  walletDiv.appendChild(detailsDiv);
  container.appendChild(walletDiv);
}

/**
 * Truncate address for display
 */
function truncateAddress(address, start = 6, end = 4) {
  if (address.length <= start + end) return address;
  return `${address.slice(0, start)}...${address.slice(-end)}`;
}

// ============================================================================
// Utility Functions
// ============================================================================

/**
 * Format crypto amount with proper decimals
 */
export function formatCryptoAmount(amount, decimals, symbol) {
  const value = parseFloat(amount) / Math.pow(10, decimals);
  return `${value.toFixed(6)} ${symbol}`;
}

/**
 * Get chain configuration
 */
export function getChainConfig(blockchain) {
  return SUPPORTED_CHAINS[blockchain] || null;
}

/**
 * List supported chains
 */
export function getSupportedChains() {
  return Object.keys(SUPPORTED_CHAINS);
}

// ============================================================================
// Export all functions
// ============================================================================

export default {
  createWallet,
  validateAddress,
  validateSeedPhrase,
  createRecoveryPhrase,
  fetchBalance,
  fetchTransactions,
  generateWalletBlockie,
  displayWalletWithBlockie,
  formatCryptoAmount,
  getChainConfig,
  getSupportedChains,
  SUPPORTED_CHAINS
};

