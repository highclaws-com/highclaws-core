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
        let tokens = self.jieba.tokenize(text, jieba_rs::TokenizeMode::Default, false);
        CustomJiebaTokenStream {
            text,
            tokens,
            index: 0,
            token: Token::default(),
            sequence_position: 0,
        }
    }
}

pub struct CustomJiebaTokenStream<'a> {
    text: &'a str,
    tokens: Vec<jieba_rs::Token<'a>>,
    index: usize,
    token: Token,
    sequence_position: usize,
}

impl<'a> TokenStream for CustomJiebaTokenStream<'a> {
    fn advance(&mut self) -> bool {
        while self.index < self.tokens.len() {
            let t = &self.tokens[self.index];
            let word = t.word.trim();
            self.index += 1;

            // Skip whitespace tokens
            if word.is_empty() {
                continue;
            }

            self.token.text.clear();
            self.token.text.push_str(word);
            self.token.offset_from = t.word.as_ptr() as usize - self.text.as_ptr() as usize;
            self.token.offset_to = self.token.offset_from + word.len();
            // Use sequential positional indices
            self.token.position = self.sequence_position;
            self.token.position_length = 1;

            self.sequence_position += 1;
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
