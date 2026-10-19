const { program } = require('commander');
const knex = require('knex');
const crypto = require('crypto');
const passhash = require('./passhash');

// Database configuration
const DB_URL = process.env.DB_URL || "postgresql://postgres:postgres@localhost/postgres";

const db = knex({
  client: 'pg',
  connection: DB_URL,
  pool: { min: 2, max: 10 }
});

// Helper to get current UTC timestamp
const now = () => new Date().toISOString();

/**
 * Initialize database schema
 * @param {boolean} reset - Whether to drop tables before creating
 */
async function initializeDB(reset = false) {
  try {
    if (reset) {
      console.log("Cleaning up and resetting database schema...");
      await db.schema.dropTableIfExists('AuthJwtConfig');
      await db.schema.dropTableIfExists('AuthRecord');
      await db.schema.dropTableIfExists('AuthEmail');
      await db.schema.dropTableIfExists('AuthOAuth2');
      await db.schema.dropTableIfExists('AuthPassword');
      await db.schema.dropTableIfExists('AuthUser');
      await db.schema.dropTableIfExists('AuthEmailCode');
    }

    console.log("Creating database tables...");

    // AuthUser table
    if (!(await db.schema.hasTable('AuthUser'))) {
      await db.schema.createTable('AuthUser', (table) => {
        table.increments('uid').primary(); // Primary Key
        table.timestamp('created_at').defaultTo(db.fn.now());
        table.timestamp('last_active').defaultTo(db.fn.now());
      });
    }

    // AuthPassword table
    if (!(await db.schema.hasTable('AuthPassword'))) {
      await db.schema.createTable('AuthPassword', (table) => {
        table.integer('uid').references('uid').inTable('AuthUser').onDelete('CASCADE').primary();
        table.string('hashed_password', 255).notNullable();
        table.timestamp('created_at').defaultTo(db.fn.now());
        table.timestamp('modified_at').defaultTo(db.fn.now());
      });
    }

    // AuthOAuth2 table
    if (!(await db.schema.hasTable('AuthOAuth2'))) {
      await db.schema.createTable('AuthOAuth2', (table) => {
        table.integer('uid').references('uid').inTable('AuthUser').onDelete('CASCADE');
        table.string('provider', 32).notNullable();
        table.string('sub', 255).notNullable();
        table.jsonb('info').defaultTo('{}');
        table.timestamp('created_at').defaultTo(db.fn.now());
        table.primary(['provider', 'sub']); // Composite primary key
        table.index(['uid']); // Needed for getOAuth2Accounts and ON DELETE CASCADE
      });
    }

    // AuthEmail table
    if (!(await db.schema.hasTable('AuthEmail'))) {
      await db.schema.createTable('AuthEmail', (table) => {
        /* we want one-to-one UID and email, hence `.unique()` here */
        table.integer('uid').references('uid').inTable('AuthUser').onDelete('CASCADE').unique();
        table.string('email', 255).primary();
        table.timestamp('created_at').defaultTo(db.fn.now());
        table.timestamp('modified_at').defaultTo(db.fn.now());
      });
    }

    // AuthUsedEmail table
    if (!(await db.schema.hasTable('AuthUsedEmail'))) {
      await db.schema.createTable('AuthUsedEmail', (table) => {
        // No ON DELETE CASCADE, keeps historical associations
        table.integer('uid').notNullable();
        table.string('email', 255).notNullable();
        table.timestamp('created_at').defaultTo(db.fn.now());
        table.primary(['uid', 'email']);
        table.index(['email']);
      });
    }

    // AuthRecord table
    if (!(await db.schema.hasTable('AuthRecord'))) {
      await db.schema.createTable('AuthRecord', (table) => {
        table.increments('id').primary();
        table.string('ip_address', 45).notNullable(); // IPv6 length
        table.integer('uid').references('uid').inTable('AuthUser').onDelete('CASCADE').nullable();
        // Login method: 'email_and_password', 'email_and_verify',
        // or an OAuth2 provider ('google', 'github')
        table.string('method', 32).notNullable();
        table.boolean('successful').notNullable();
        table.timestamp('timestamp').defaultTo(db.fn.now());

        // Indexes for efficient time-series lookups (used by getLoginAttempts)
        table.index(['ip_address', 'timestamp']);
        table.index(['uid', 'timestamp']);
        table.index(['timestamp']); // Useful for time-based cleanup/queries
      });
    }

    // AuthEmailCode table
    if (!(await db.schema.hasTable('AuthEmailCode'))) {
      await db.schema.createTable('AuthEmailCode', (table) => {
        table.increments('id').primary();
        table.string('ip_address', 45).notNullable();
        table.string('email', 255).notNullable();
        table.string('salt', 255).notNullable();
        table.string('verification_code', 64).notNullable();
        table.timestamp('timestamp').defaultTo(db.fn.now());

        table.index(['ip_address', 'email', 'timestamp']);
        table.index(['email', 'salt']);
        table.index(['timestamp']);
      });
    }

    // AuthJwtConfig table
    if (!(await db.schema.hasTable('AuthJwtConfig'))) {
      await db.schema.createTable('AuthJwtConfig', (table) => {
        table.string('key', 64).primary();
        table.text('value').notNullable();
        table.timestamp('modified_at').defaultTo(db.fn.now());
      });
    }

    console.log("Database initialized successfully.");
  } catch (err) {
    console.error("Error initializing database:", err);
    process.exit(1);
  }
}

/**
 * Normalizes an email address for fraud prevention (Sybil attack mitigation).
 *
 * It strips subaddressing defined by RFC 5233 (the '+' symbol and everything after it,
 * widely supported by Outlook, iCloud, Fastmail, ProtonMail, etc.), and specifically
 * handles Gmail's dot-aliasing trick.
 *
 * @param {string} rawEmail - The raw email to be normalized
 * @returns {string} The normalized email
 */
function normalizeEmail(rawEmail) {
  let email = rawEmail.trim().toLowerCase();
  let [local, domain] = email.split('@');

  // 1. Strip everything after '+' (standard RFC 5233 subaddressing)
  // Supported by Outlook, iCloud, ProtonMail, Fastmail, Gmail, etc.
  const plusIndex = local.indexOf('+');
  if (plusIndex !== -1) {
    local = local.substring(0, plusIndex);
  }

  // 2. Gmail specific: ignore dots and treat googlemail.com as gmail.com
  if (domain === 'gmail.com' || domain === 'googlemail.com') {
    local = local.replace(/\./g, '');
    domain = 'gmail.com';
  }

  return `${local}@${domain}`;
}

/**
 * Records a user's associated email in AuthUsedEmail for fraud prevention.
 * @param {number} uid - The user's ID
 * @param {string} email - The raw email to be normalized and recorded
 * @param {Object} trx - The transaction or database instance to use
 */
async function recordUsedEmail(uid, email, trx) {
  if (!email) return;
  const normalized = normalizeEmail(email);
  await trx('AuthUsedEmail')
    .insert({ uid, email: normalized })
    .onConflict(['uid', 'email']).ignore();
}

/**
 * Create or map a user (with only email)
 * @param {string} email
 * @returns {Promise<[number, boolean]>} [uid, newly_created]
 */
async function createOrMapUserWithEmail(email) {
  const trx = await db.transaction();
  try {
    const existing = await trx('AuthEmail').where({ email }).first();
    if (existing) {
      await trx.commit();
      return [existing.uid, false];
    }

    const [user] = await trx('AuthUser').insert({
      created_at: now(),
      last_active: now()
    }).returning('uid');

    await trx('AuthEmail').insert({
      uid: user.uid,
      email: email,
      created_at: now(),
      modified_at: now()
    });

    await recordUsedEmail(user.uid, email, trx);

    await trx.commit();
    return [user.uid, true];

  } catch (err) {
    await trx.rollback();
    throw new Error(`Error creating/mapping user: ${err.message}`);
  }
}

/**
 * Create or map a user (with OAuth2 info)
 * @param {string} provider
 * @param {string} sub
 * @param {Object} info
 * @returns {Promise<[number, boolean]>} [uid, newly_created]
 */
async function createOrMapUserWithOauth2(provider, sub, info) {
  const trx = await db.transaction();
  try {
    const existing = await trx('AuthOAuth2').where({ provider, sub }).first();
    if (existing) {
      await trx('AuthOAuth2').where({ provider, sub }).update({ info });
      await trx.commit();
      return [existing.uid, false];
    }

    if (info.email) {
      const existingEmail = await trx('AuthEmail').where({ email: info.email }).first();
      if (existingEmail) {
        await trx('AuthOAuth2').insert({
          uid: existingEmail.uid,
          provider,
          sub,
          info,
          created_at: now()
        });
        await trx.commit();
        return [existingEmail.uid, false];
      }
    }

    const [user] = await trx('AuthUser').insert({
      created_at: now(),
      last_active: now()
    }).returning('uid');

    await trx('AuthOAuth2').insert({
      uid: user.uid,
      provider,
      sub,
      info,
      created_at: now()
    });

    if (info.email) {
      await trx('AuthEmail').insert({
        uid: user.uid,
        email: info.email,
        created_at: now(),
        modified_at: now()
      });
      await recordUsedEmail(user.uid, info.email, trx);
    }

    await trx.commit();
    return [user.uid, true];

  } catch (err) {
    await trx.rollback();
    throw new Error(`Error creating/mapping user with OAuth2: ${err.message}`);
  }
}

/**
 * Bind or change password for a user by UID
 * @param {number} uid
 * @param {string} password
 */
async function bindOrChangePassword(uid, password) {
  try {
    const hashedPassword = await passhash.hashPassword(password);

    // Upsert password
    await db('AuthPassword')
      .insert({
        uid: uid,
        hashed_password: hashedPassword,
        created_at: now(),
        modified_at: now()
      })
      .onConflict('uid')
      .merge({
        hashed_password: hashedPassword,
        modified_at: now()
      });

  } catch (err) {
    throw new Error(`Error changing password: ${err.message}`);
  }
}

/**
 * Bind or change email for a user by UID
 * @param {number} uid
 * @param {string} email
 */
async function bindOrChangeEmail(uid, email) {
  try {
    await db('AuthEmail')
      .insert({
        uid: uid,
        email: email,
        created_at: now(),
        modified_at: now()
      })
      .onConflict('uid')
      .merge({
        email: email,
        modified_at: now()
      });

    await recordUsedEmail(uid, email, db);
  } catch (err) {
    if (err.code === '23505' || (err.message && err.message.match(/unique constraint/i))) {
      throw new Error('already_registered');
    }
    throw new Error(`Error binding/changing email: ${err.message}`);
  }
}

/**
 * Bind an OAuth2 account to a user
 * @param {number} uid
 * @param {string} provider
 * @param {string} sub
 * @param {Object} info
 */
async function bindOAuth2Account(uid, provider, sub, info = {}) {
  try {
    const existing = await db('AuthOAuth2').where({ provider, sub }).first();
    if (existing) {
      if (existing.uid === uid) {
        // Already bound to this exact user. Just update the info in case it changed.
        await db('AuthOAuth2').where({ provider, sub }).update({ info });
        return;
      }
      throw new Error(`already_registered`);
    }

    await db('AuthOAuth2').insert({
      uid: uid,
      provider: provider,
      sub: sub,
      info: info,
      created_at: now()
    });
  } catch (err) {
    throw new Error(`Error binding OAuth2 account: ${err.message}`);
  }
}

/**
 * Get all OAuth2 accounts bound to a user
 */
async function getOAuth2Accounts(uid) {
  try {
    return await db('AuthOAuth2')
      .where({ uid })
      .select('provider', 'sub', 'created_at');
  } catch (err) {
    throw new Error(`Error getting OAuth2 accounts: ${err.message}`);
  }
}

/**
 * Get user by a specific field.
 * Common usages:
 * - By Email: getUserBy('AuthEmail.email', 'user@example.com')
 * - By UID: getUserBy('AuthUser.uid', 1)
 *
 * @param {string} field - The database field to search by
 * @param {string|number} value - The value to search for
 * @returns {Promise<Object|undefined>} User object joined with email info
 */
async function getUserBy(field, value) {
  try {
    return await db('AuthUser')
      .leftJoin('AuthEmail', 'AuthUser.uid', 'AuthEmail.uid')
      .leftJoin('AuthPassword', 'AuthUser.uid', 'AuthPassword.uid')
      .where(field, value)
      .select(
        'AuthUser.uid',
        'AuthUser.created_at',
        'AuthUser.last_active',
        'AuthEmail.email',
        'AuthPassword.hashed_password'
      )
      .first();
  } catch (err) {
    throw new Error(`Error fetching user: ${err.message}`);
  }
}

async function deleteUserByUid(uid) {
  return await db('AuthUser').where({ uid }).del();
}

/**
 * Store login attempt
 * @param {string} ip_address
 * @param {number|null} uid - User ID if known, null otherwise
 * @param {string} method - Login method, e.g. 'email_and_password' or 'google'
 * @param {boolean} success
 */
async function storeLoginAttempt(ip_address, uid, method, success) {
  try {
    await db('AuthRecord').insert({
      ip_address,
      uid, // Can be null if user not found
      method,
      successful: success,
      timestamp: now()
    });

    // Update last_active if successful and user exists
    if (success && uid) {
        await db('AuthUser').where({ uid }).update({ last_active: now() });
    }
  } catch (err) {
    console.error("Error storing login attempt:", err);
  }
}

/**
 * Get login attempts
 * @param {string|null} ip_address
 * @param {number|null} uid
 * @param {number} max_minutes
 * @returns {Promise<[number, Array]>} [consecutive_failures, records]
 */
async function getLoginAttempts(ip_address, uid, max_minutes) {
  if (max_minutes <= 0) {
    throw new Error("max_minutes must be greater than 0");
  }
  try {
    const since = new Date(Date.now() - max_minutes * 60 * 1000).toISOString();
    let query = db('AuthRecord').where('timestamp', '>=', since);
    if (ip_address) {
      query = query.where('ip_address', ip_address);
    }
    if (uid) {
      query = query.where('uid', uid);
    }
    const records = await query.orderBy('timestamp', 'desc');

    let consec_fails = 0;
    for (const record of records) {
      if (record.successful) {
        break;
      }
      consec_fails += 1;
    }
    return [consec_fails, records];

  } catch (err) {
    console.error("Error getting login attempts:", err);
    return [0, []];
  }
}

/**
 * Store email verification attempt
 * @param {string} ip_address
 * @param {string} email
 * @param {string} salt
 * @param {string} verification_code
 */
async function storeEmailCode(ip_address, email, salt, verification_code) {
  try {
    await db('AuthEmailCode').insert({
      ip_address,
      email,
      salt,
      verification_code,
      timestamp: now()
    });
  } catch (err) {
    console.error("Error storing email record:", err);
  }
}

/**
 * Get email record by salt
 * @param {string} email
 * @param {string} salt
 * @returns {Promise<Object|null>}
 */
async function getEmailCodeBySalt(email, salt) {
  try {
    return await db('AuthEmailCode')
      .where('email', email)
      .andWhere('salt', salt)
      .first();
  } catch (err) {
    console.error("Error getting email record:", err);
    return null;
  }
}

/**
 * Get email records count by IP or Email within timeframe
 * @param {string} ip_address
 * @param {string} email
 * @param {number} max_minutes
 * @returns {Promise<{ipCount: number, emailCount: number}>}
 */
async function getEmailCodeReqCnt(ip_address, email, max_minutes) {
  try {
    const since = new Date(Date.now() - max_minutes * 60 * 1000).toISOString();

    const [ipCountRes] = await db('AuthEmailCode')
      .where('timestamp', '>=', since)
      .andWhere('ip_address', ip_address)
      .count('* as count');

    const [emailCountRes] = await db('AuthEmailCode')
      .where('timestamp', '>=', since)
      .andWhere('ip_address', ip_address)
      .andWhere('email', email)
      .count('* as count');

    return {
      ipCount: parseInt(ipCountRes.count, 10),
      emailCount: parseInt(emailCountRes.count, 10)
    };
  } catch (err) {
    console.error("Error getting email records:", err);
    return { ipCount: 0, emailCount: 0 };
  }
}

/**
 * Rotate JWT Secret
 * @returns {Promise<string>} New secret
 */
async function rotateJwtSecret() {
  const newSecret = crypto.randomBytes(2048).toString('hex');
  try {
    await db('AuthJwtConfig')
      .insert({
        key: 'jwt_secret',
        value: newSecret,
        modified_at: now()
      })
      .onConflict('key')
      .merge({
        value: newSecret,
        modified_at: now()
      });
    return newSecret;

  } catch (err) {
    throw new Error(`Error rotating JWT secret: ${err.message}`);
  }
}

/**
 * Get JWT Secret
 * @returns {Promise<string>} Secret
 */
async function getJwtSecret() {
  try {
    const config = await db('AuthJwtConfig').where({ key: 'jwt_secret' }).first();
    if (config) {
      return config.value;
    }
    return await rotateJwtSecret();

  } catch (err) {
    console.error("Error getting JWT secret:", err);
    throw err;
  }
}

module.exports = {
  db,
  initializeDB,
  createOrMapUserWithEmail,
  createOrMapUserWithOauth2,
  bindOrChangePassword,
  bindOrChangeEmail,
  bindOAuth2Account,
  getOAuth2Accounts,
  getUserBy,
  storeLoginAttempt,
  getLoginAttempts,
  storeEmailCode,
  getEmailCodeBySalt,
  getEmailCodeReqCnt,
  rotateJwtSecret,
  getJwtSecret,
  deleteUserByUid
};

// Main execution block
if (require.main === module) {
  const avail_fields = '[AuthUser.uid, AuthEmail.email]'
  program
    .arguments('[args...]')
    .option('--reset', 'Reset and then initialize database (with an admin)')
    .option('--lookup-user-by', `Lookup user by any of ${avail_fields} and ID`)
    .option('--bind-or-change-password', 'Bind or change password for user by email')
    .option('--change-email', 'Bind or change email for user by email')
    .option('--bind-oauth', 'Bind an OAuth2 account to user by email')
    .option('--verify-email-and-password', 'Verify email and password')
    .option('--rotate-jwt', 'Rotate the JWT secret')
    .option('--block-billing', 'Block purchases for an email (stored normalized)')
    .parse(process.argv);

  const options = program.opts();
  const emailize = (name) => {
    if (name.includes('@')) {
      return name;
    } else {
      return `${name}@${name}.local`;
    }
  };

  // We need to handle async execution in top-level
  (async () => {
    try {
      if (options.reset) {
        await initializeDB(true);

        /* create admin */
        const [adminUid] = await createOrMapUserWithEmail(emailize('admin'));
        await bindOrChangePassword(adminUid, 'changeme!');

        /* for test: bind oauth account */
        await bindOAuth2Account(adminUid, 'local', 'foreign-admin', {'age': 20});

        /* for test: a user without a password (only verified email) */
        await createOrMapUserWithEmail(emailize('no_password_user'));

        /* for test: a user without a password (only through OAuth2) */
        const [testUid] = await createOrMapUserWithOauth2('local', 'oauth_only_user', {'age': 30});

        /* for test: bind email */
        await bindOrChangeEmail(testUid, 'oauth_only_user@bind_mail.local');

      } else if (options.lookupUserBy) {
        const [field, id] = program.args;
        if (!field || !id) {
           console.error("Error: Please provide field and ID arguments.");
           process.exit(1);
        }
        const user = await getUserBy(field, id);
        if (user) {
          console.log('[found user]', user);
        } else {
          console.log("User not found.");
        }

      } else if (options.bindOrChangePassword) {
        const [email, password] = program.args;
        if (!email || !password) {
           console.error("Error: Please provide email and password arguments.");
           process.exit(1);
        }
        const user = await getUserBy('AuthEmail.email', emailize(email));
        if (!user) {
            console.error(`User ${email} not found.`);
            process.exit(1);
        }
        await bindOrChangePassword(user.uid, password);

      } else if (options.changeEmail) {
        const [email, newEmail] = program.args;
        if (!email || !newEmail) {
           console.error("Error: Please provide current email and new email arguments.");
           process.exit(1);
        }
        const user = await getUserBy('AuthEmail.email', emailize(email));
        if (!user) { console.error(`User ${email} not found.`); process.exit(1); }
        await bindOrChangeEmail(user.uid, emailize(newEmail));

      } else if (options.bindOauth) {
        const [email, provider, sub] = program.args;
        if (!email || !provider || !sub) {
           console.error("Error: Please provide email, provider, and sub arguments.");
           process.exit(1);
        }
        const user = await getUserBy('AuthEmail.email', emailize(email));
        if (!user) { console.error(`User ${email} not found.`); process.exit(1); }
        await bindOAuth2Account(user.uid, provider, sub);

      } else if (options.verifyEmailAndPassword) {
        const [email, password] = program.args;
        if (!email || !password) {
           console.error("Error: Please provide email and password arguments.");
           process.exit(1);
        }
        const user = await getUserBy('AuthEmail.email', emailize(email));

        if (user) {
          console.log('[found user]', user)
          let successful = false;
          if (user.hashed_password) {
            successful = await passhash.verifyPassword(user.hashed_password, password);
            console.log('verify successful?', successful);
          } else {
            console.log("User has no password set (OAuth2 only?)");
          }
          await storeLoginAttempt("127.0.0.1", user.uid, 'email_and_password', successful);
        } else {
          await storeLoginAttempt("127.0.0.1", null, 'email_and_password', false);
          console.log("User not found.");
        }

        const N = 5;
        const [attempts, records] = await getLoginAttempts("127.0.0.1", user ? user.uid : null, N);
        console.log(`Failed consecutive attempts in last ${N} mins: ${attempts}`);
        console.log(records)

      } else if (options.blockBilling) {
        const [email] = program.args;
        if (!email) {
           console.error("Error: Please provide an email argument.");
           process.exit(1);
        }
        const normalized = normalizeEmail(email);
        await db('BillingBlockedEmail')
          .insert({ email: normalized })
          .onConflict('email').ignore();
        console.log('[blocked email]', normalized);

      } else if (options.rotateJwt) {
        const newSecret = await rotateJwtSecret();
        const secret = await getJwtSecret();
        if (newSecret !== secret) {
          throw new Error("Consistency check failed!");
        } else {
          console.log(`New secret: ${secret.substring(0, 5)}...`);
        }

      } else {
        program.help();
      }

    } catch (err) {
        console.error("An unexpected error occurred:", err);
    } finally {
        await db.destroy();
    }

  })(); /* end top-level async */
} /* end main module */
