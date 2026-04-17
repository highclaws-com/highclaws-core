const { Command } = require('commander');
const program = new Command();
program
  .command('fts-search <query>')
  .option('-s, --snippet-length <length>', 'Snippet length', (val) => parseInt(val, 10), 200)
  .action((query, options) => {
    console.log(options);
  });
program.parse(process.argv);
