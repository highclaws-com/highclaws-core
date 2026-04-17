use jieba_rs::Jieba;
use tantivy::tokenizer::{Token, TokenStream, Tokenizer};

#[derive(Clone)]
pub struct CustomJiebaTokenizer {
    jieba: std::sync::Arc<Jieba>,
}

impl CustomJiebaTokenizer {
    pub fn new(jieba: Jieba) -> Self {
        Self {
            jieba: std::sync::Arc::new(jieba),
        }
    }
}

impl Tokenizer for CustomJiebaTokenizer {
    type TokenStream<'a> = CustomJiebaTokenStream<'a>;

    fn token_stream<'a>(&mut self, text: &'a str) -> Self::TokenStream<'a> {
        // For high recall: 'Search' mode breaks terms into many possible sub-words.
        let tokens = self.jieba.tokenize(text, jieba_rs::TokenizeMode::Search, true);
        CustomJiebaTokenStream {
            text,
            tokens,
            index: 0,
            token: Token::default(),
        }
    }
}

pub struct CustomJiebaTokenStream<'a> {
    text: &'a str,
    tokens: Vec<jieba_rs::Token<'a>>,
    index: usize,
    token: Token,
}

impl<'a> TokenStream for CustomJiebaTokenStream<'a> {
    fn advance(&mut self) -> bool {
        while self.index < self.tokens.len() {
            let t = &self.tokens[self.index];
            let word = t.word.trim();
            self.index += 1;

            // Skip whitespace tokens entirely to keep phrase offsets correct
            if word.is_empty() {
                continue;
            }

            self.token.text.clear();
            self.token.text.push_str(word);
            self.token.offset_from = t.word.as_ptr() as usize - self.text.as_ptr() as usize;
            self.token.offset_to = self.token.offset_from + word.len();

            // Map position natively to character offsets!
            self.token.position = t.start;
            self.token.position_length = t.end - t.start;

            return true;
        }
        false
    }

    fn token(&self) -> &Token {
        &self.token
    }

    fn token_mut(&mut self) -> &mut Token {
        &mut self.token
    }
}
