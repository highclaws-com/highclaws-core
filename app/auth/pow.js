const jwt = require('jsonwebtoken');
const crypto = require('crypto');
const { generate, solve, verify } = require('busybot');

// At difficulty 100:
// 1279, 2203, 2281, 3217, 4253, 4423: normal challenges taking seconds
// 9689, 9941, 11213, 19937, 21701, 23209: very difficult challenges taking 10s to minutes
const POW_DIFFICULTY = parseInt(process.env.POW_DIFFICULTY || "100");
const MERSENNE_EXPONENT = 4423;
const POW_EXP_MINUTES = 1; /* JWT expire minutes */

// spent salt cache, scheduled for removal after JWT expires to avoid replay attack
const spentSalts = new Set();

/**
 * Generate a signed PoW challenge
 * @returns {Promise<Object>} { challenge, challengeToken }
 */
async function generatePowChallenge(secret) {
  /* generate a random busybot challenge */
  const challenge = await generate({
    forMersenneExponent: MERSENNE_EXPONENT,
    withDifficulty: POW_DIFFICULTY
  });

  const salt = crypto.randomBytes(16).toString('hex');

  // Sign the challenge and a salt
  const challengeToken = jwt.sign({
    salt: salt, /* to make it even harder to re-use a challenge token */
    challenge: challenge,
    exp: Math.floor(Date.now() / 1000) + (POW_EXP_MINUTES * 60)
  }, secret, { algorithm: 'HS256' });

  return { challenge, challengeToken };
}

/**
 * Verify a PoW solution and prevent replay
 * @param {string} secret
 * @param {Object} challenge
 * @param {string} challengeToken
 * @param {any} solution
 * @returns {Promise<[boolean, string|null]>}
 */
async function verifyPowSolution(secret, challenge, challengeToken, solution) {
  try {
    // 1. Verify the challenge token and expiration
    const decoded = jwt.verify(challengeToken, secret, { algorithms: ['HS256'] });

    // 2. Check if this specific challenge instance was already spent (Replay Protection)
    if (spentSalts.has(decoded.salt)) {
      return [false, null];
    }

    // 3. We could distrust challenge and rely on only JWT decoded.challenge.
    // But why not? this is another layer of security -- client santiy check!
    if (JSON.stringify(decoded.challenge) !== JSON.stringify(challenge)) {
      return [false, null];
    }

    // 4. Verify the mathematical solution
    const isValid = await verify(decoded.challenge, solution);

    if (isValid) {
      // Mark as used. We only store the salt IF the solution was actually correct.
      // This protects memory from being filled with cheap DoS.
      spentSalts.add(decoded.salt);

      // Schedule removal from cache after the token would have expired anyway
      setTimeout(() => spentSalts.delete(decoded.salt), POW_EXP_MINUTES * 60 * 1000);
      return [true, decoded.salt];
    }

    return [false, null];

  } catch (err) {
    return [false, null];
  }
}

module.exports = {
  generatePowChallenge,
  verifyPowSolution
};

if (require.main === module) {
  const { program } = require('commander');
  program
    .option('-d, --difficulty <number>', 'PoW difficulty', POW_DIFFICULTY)
    .option('-e, --exponent <number>', 'Mersenne exponent', MERSENNE_EXPONENT)
    .parse(process.argv);

  const options = program.opts();
  const diff = parseInt(options.difficulty);
  const exp = parseInt(options.exponent);

  (async () => {
    console.log(`--- PoW Performance Test ---`);
    console.log(`Difficulty: ${diff}`);
    console.log(`Exponent:   ${exp}`);
    console.log(`----------------------------`);

    // 1. Generation
    const startGen = Date.now();
    const challenge = await generate({ forMersenneExponent: exp, withDifficulty: diff });
    console.log(`Gen time:    ${Date.now() - startGen}ms`);

    // 2. Solving (Simulating Client Side)
    console.log(`Solving (Client Side)...`);
    const startSolve = Date.now();
    const solution = await solve(challenge);
    const solveTime = Date.now() - startSolve;
    console.log(`Solve time:  ${solveTime}ms`);

    // 3. Verification (Server Side)
    const startVerify = Date.now();
    const isValid = await verify(challenge, solution);
    console.log(`Verify time: ${Date.now() - startVerify}ms`);
    console.log(`Is Valid:    ${isValid}`);
  })();
}
