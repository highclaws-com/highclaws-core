/**
 * Password Hashing Module using Argon2
 *
 * PROS OF USING ARGON2:
 * 1. State-of-the-art: Winner of the Password Hashing Competition (PHC).
 * 2. GPU/ASIC Resistance: It is a memory-hard function, meaning attackers cannot
 *    efficiently parallelize cracking it on graphic cards or specialized hardware.
 * 3. Configurable: Parameters like memory cost, time cost (iterations), and parallelism
 *    can be adjusted as hardware improves to maintain security without code changes.
 *
 * You cannot verify a password by running `argon2.hash(password) === hashed`.
 * Argon2 automatically generates a cryptographically secure, random salt every
 * single time `hash()` is called. Therefore, hashing the same password 100 times
 * independently yields 100 completely different strings.
 * Salt prevents Rainbow Table attacks, making it hard to decipher even if DB is cracked.
 */
const argon2 = require('argon2');

/**
 * Hashes a password using Argon2.
 * @param {string} password The password to hash.
 * @returns {Promise<string>} The hashed password.
 */
async function hashPassword(password) {
  try {
    return await argon2.hash(password);
  } catch (err) {
    throw new Error(`Hashing failed: ${err.message}`);
  }
}

/**
 * Verifies a password against a hash using Argon2.
 * @param {string} hashed The hashed password.
 * @param {string} password The password to verify.
 * @returns {Promise<boolean>} True if the password matches, false otherwise.
 */
async function verifyPassword(hashed, password) {
  try {
    return await argon2.verify(hashed, password);
  } catch (err) {
    // Return false on verification errors (e.g., invalid hash format)
    return false;
  }
}

module.exports = {
  hashPassword,
  verifyPassword
};
