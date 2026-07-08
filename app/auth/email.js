const fs = require('fs');
const path = require('path');
const { program } = require('commander');
const { Resend } = require('resend');

const EMAIL_DOMAIN = process.env.EMAIL_DOMAIN;
const EMAIL_SMTP_KEY = process.env.EMAIL_SMTP_KEY;
let resend = null;

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function renderTemplate(template, values) {
  let rendered = template;
  for (const [key, value] of Object.entries(values)) {
    rendered = rendered.replaceAll(`__${key}__`, escapeHtml(value));
  }
  return rendered;
}

async function send_email(receiver, subject, html) {
  if (!EMAIL_SMTP_KEY) {
    console.error("Email Error: EMAIL_SMTP_KEY is not set.");
    return [false, "Email service not configured"];
  }

  try {
    if (!resend) {
      resend = new Resend(EMAIL_SMTP_KEY);
    }

    const { data, error } = await resend.emails.send({
      from: `${EMAIL_DOMAIN} <clawscode@${EMAIL_DOMAIN}>`,
      to: [receiver],
      subject,
      html
    });

    if (error) {
      console.error("Resend API Error:", error);
      return [false, error];
    }

    return [true, data];

  } catch (err) {
    console.error("Email processing error:", err.message);
    return [false, err.message];
  }
}

async function email_code(
  receiver,
  code,
  subject,
  title,
  description,
  footer = "If you didn't make this request, you can safely ignore this email."
) {
  const htmlPath = path.join(__dirname, 'email.html');
  const htmlTemplate = fs.readFileSync(htmlPath, 'utf8');
  const normalizedCode = String(code).toUpperCase();
  const html = renderTemplate(htmlTemplate, {
    TITLE: title,
    DESCRIPTION: description,
    CODE: normalizedCode,
    FOOTER: footer,
  });

  return send_email(receiver, subject, html);
}

if (require.main === module) {
  program
    .option('--sendto <email>', 'the test email address.')
    .option('--code <code>', 'test verification code', '123456')
    .option('--subject <subject>', 'test email subject')
    .option('--title <title>', 'test email title', 'Verification code')
    .option('--description <description>', 'test email description', 'Enter the following code to continue:')
    .option('--footer <footer>', 'test email footer')
    .parse(process.argv);

  const options = program.opts();

  if (!options.sendto) {
    console.error("Error: --sendto <email> is required.");
    process.exit(1);
  }

  (async () => {
    const code = String(options.code).toUpperCase();
    console.log(`Sending test code ${code} to ${options.sendto}...`);
    const [success, result] = await email_code(
      options.sendto,
      code,
      options.subject || `${code} is your code`,
      options.title,
      options.description,
      options.footer
    );
    if (success) {
      console.log("Email sent successfully!", result);
    } else {
      console.error("Failed to send email.");
    }
  })();
}

module.exports = {
  email_code
};
