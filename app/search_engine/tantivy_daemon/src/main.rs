use axum::{
    extract::{Query, State},
    routing::{get, post},
    Json, Router,
};
use cang_jie::{CangJieTokenizer, CANG_JIE};
use serde::{Deserialize, Serialize};
use std::sync::Arc;
use tantivy::collector::TopDocs;
use tantivy::query::QueryParser;
use tantivy::schema::{IndexRecordOption, Schema, TextFieldIndexing, TextOptions, STORED, STRING};
use tantivy::{Index, IndexWriter};
use tantivy::directory::MmapDirectory;

#[derive(Clone)]
struct AppState {
    index: Index,
    writer: Arc<tokio::sync::Mutex<IndexWriter>>,
}

#[derive(Deserialize)]
struct IndexRequest {
    file_hash: String,
    text: String,
    #[serde(default)]
    tags: Vec<String>,
}

#[derive(Deserialize)]
struct IndexQuery {
    commit: Option<bool>,
}

#[derive(Deserialize)]
struct DeleteRequest {
    hashes: Vec<String>,
}

#[derive(Deserialize)]
struct SearchQuery {
    q: String,
    #[serde(default)]
    tags: Option<Vec<String>>,
    limit: Option<usize>,
    snippet_length: Option<usize>,
}

#[derive(Serialize)]
struct SearchResponse {
    file_hash: String,
    score: f32,
    snippet: String,
}

#[derive(Deserialize)]
struct DocsRequest {
    hashes: Vec<String>,
}

#[derive(Serialize)]
struct DocsResponse {
    docs: std::collections::HashMap<String, String>,
}

#[tokio::main]
async fn main() {
    tracing_subscriber::fmt::init();

    let mut schema_builder = Schema::builder();

    schema_builder.add_text_field("file_hash", STRING | STORED);

    let text_indexing = TextFieldIndexing::default()
        .set_tokenizer(CANG_JIE)
        .set_index_option(IndexRecordOption::WithFreqsAndPositions);
    let text_options = TextOptions::default()
        .set_indexing_options(text_indexing)
        .set_stored();
    schema_builder.add_text_field("text", text_options);
    // Use STRING to index the tags for exact-match filtering (no tokenization).
    // Do NOT use STORED, as we only need to filter by tags, not retrieve them, saving disk space.
    schema_builder.add_text_field("tags", STRING);

    let schema = schema_builder.build();

    let index_path = std::path::Path::new("../tantivy_index");
    std::fs::create_dir_all(&index_path).unwrap();
    let mmap_directory = MmapDirectory::open(&index_path).unwrap();

    let index = match Index::open(mmap_directory.clone()) {
        Ok(idx) => idx,
        Err(_) => Index::create(mmap_directory, schema.clone(), tantivy::IndexSettings::default()).unwrap(),
    };

    index.tokenizers().register(CANG_JIE, CangJieTokenizer::default());

    // Allocate a 50 MB memory arena for the IndexWriter to buffer documents before flushing to disk.
    let writer = index.writer(50_000_000).unwrap();
    let state = AppState {
        index,
        writer: Arc::new(tokio::sync::Mutex::new(writer)),
    };

    let app = Router::new()
        .route("/index_docs", post(index_docs))
        .route("/delete", post(delete_docs))
        .route("/search", get(search))
        .route("/docs", post(get_docs))
        .with_state(state);

    let listener = tokio::net::TcpListener::bind("127.0.0.1:8080").await.unwrap();
    println!("Tantivy FTS daemon running on http://127.0.0.1:8080");
    axum::serve(listener, app).await.unwrap();
}

async fn index_docs(
    State(state): State<AppState>,
    Query(query): Query<IndexQuery>,
    Json(payload): Json<Vec<IndexRequest>>,
) -> Json<&'static str> {
    let schema = state.index.schema();
    let file_hash_field = schema.get_field("file_hash").unwrap();
    let text_field = schema.get_field("text").unwrap();
    let tags_field = schema.get_field("tags").unwrap();

    let mut writer = state.writer.lock().await;

    for req in payload {
        let mut doc = tantivy::Document::default();
        doc.add_text(file_hash_field, &req.file_hash);
        doc.add_text(text_field, &req.text);
        for tag in req.tags {
            doc.add_text(tags_field, &tag);
        }
        writer.add_document(doc).unwrap();
    }

    if query.commit.unwrap_or(true) {
        writer.commit().unwrap();
    }

    Json("ok")
}

async fn delete_docs(
    State(state): State<AppState>,
    Query(query): Query<IndexQuery>,
    Json(payload): Json<DeleteRequest>,
) -> Json<&'static str> {
    let schema = state.index.schema();
    let file_hash_field = schema.get_field("file_hash").unwrap();

    let mut writer = state.writer.lock().await;
    for hash in payload.hashes {
        let term = tantivy::Term::from_field_text(file_hash_field, &hash);
        writer.delete_term(term);
    }

    if query.commit.unwrap_or(true) {
        writer.commit().unwrap();
    }

    Json("ok")
}

async fn search(State(state): State<AppState>, Query(query): Query<SearchQuery>) -> Json<Vec<SearchResponse>> {
    let reader = state.index.reader().unwrap();
    let searcher = reader.searcher();

    let schema = state.index.schema();
    let file_hash_field = schema.get_field("file_hash").unwrap();
    let text_field = schema.get_field("text").unwrap();

    let query_parser = QueryParser::for_index(&state.index, vec![text_field]);
    let parsed_query = match query_parser.parse_query(&query.q) {
        Ok(q) => q,
        Err(_) => return Json(vec![]),
    };

    let final_query: Box<dyn tantivy::query::Query> = if let Some(tags) = &query.tags {
        if tags.is_empty() {
            parsed_query
        } else {
            let tags_field = schema.get_field("tags").unwrap();
            let mut sub_queries: Vec<(tantivy::query::Occur, Box<dyn tantivy::query::Query>)> = vec![
                (tantivy::query::Occur::Must, parsed_query),
            ];

            for tag in tags {
                let tag_term = tantivy::Term::from_field_text(tags_field, tag);
                let tag_query = tantivy::query::TermQuery::new(tag_term, IndexRecordOption::Basic);
                sub_queries.push((tantivy::query::Occur::Must, Box::new(tag_query)));
            }

            Box::new(tantivy::query::BooleanQuery::new(sub_queries))
        }
    } else {
        parsed_query
    };

    let limit = query.limit.unwrap_or(10);
    let top_docs = searcher.search(&final_query, &TopDocs::with_limit(limit)).unwrap();

    let mut snippet_generator = tantivy::SnippetGenerator::create(&searcher, &*final_query, text_field).unwrap();
    let snippet_length = query.snippet_length.unwrap_or(150);
    snippet_generator.set_max_num_chars(snippet_length);

    let mut results = Vec::new();
    for (score, doc_address) in top_docs {
        let retrieved_doc = searcher.doc(doc_address).unwrap();
        let file_hash = retrieved_doc.get_first(file_hash_field).unwrap().as_text().unwrap().to_string();

        let snippet = snippet_generator.snippet_from_doc(&retrieved_doc);

        results.push(SearchResponse {
            file_hash,
            score,
            snippet: snippet.to_html(),
        });
    }

    Json(results)
}

async fn get_docs(State(state): State<AppState>, Json(payload): Json<DocsRequest>) -> Json<DocsResponse> {
    let reader = state.index.reader().unwrap();
    let searcher = reader.searcher();

    let schema = state.index.schema();
    let file_hash_field = schema.get_field("file_hash").unwrap();
    let text_field = schema.get_field("text").unwrap();

    let mut docs = std::collections::HashMap::new();

    for hash in payload.hashes {
        let term = tantivy::Term::from_field_text(file_hash_field, &hash);
        let query = tantivy::query::TermQuery::new(term, tantivy::schema::IndexRecordOption::Basic);
        let top_docs = searcher.search(&query, &TopDocs::with_limit(1)).unwrap();
        if let Some((_, doc_address)) = top_docs.first() {
            let retrieved_doc = searcher.doc(*doc_address).unwrap();
            if let Some(text_val) = retrieved_doc.get_first(text_field) {
                if let Some(text) = text_val.as_text() {
                    docs.insert(hash, text.to_string());
                }
            }
        }
    }

    Json(DocsResponse { docs })
}
