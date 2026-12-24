use image::{DynamicImage, ImageFormat, RgbImage, codecs::jpeg::JpegEncoder, imageops::FilterType};
use sha2::Digest;
use std::{io::Cursor, time::Instant};

fn encode(image: &DynamicImage, quality: u8) -> Vec<u8> {
    let mut out = Cursor::new(Vec::new());
    JpegEncoder::new_with_quality(&mut out, quality).encode_image(image).unwrap();
    out.into_inner()
}
fn plain(bytes: &[u8]) -> DynamicImage { DynamicImage::ImageRgb8(image::load_from_memory(bytes).unwrap().into_rgb8()) }
fn scaled(bytes: &[u8], edge: u16) -> DynamicImage {
    let mut decoder = jpeg_decoder::Decoder::new(Cursor::new(bytes));
    let (w, h) = decoder.scale(edge, edge).unwrap();
    let pixels = decoder.decode().unwrap();
    DynamicImage::ImageRgb8(RgbImage::from_raw(w.into(), h.into(), pixels).unwrap())
}
fn two_step(image: DynamicImage, edge: u32) -> DynamicImage {
    let image = if image.width().max(image.height()) >= edge * 4 { image.thumbnail(edge * 2, edge * 2) } else { image };
    image.resize(edge, edge, FilterType::Triangle)
}
fn time<T>(n: usize, mut work: impl FnMut() -> T) -> (f64, f64, T) {
    let mut last = work();
    let mut times: Vec<f64> = (0..n).map(|_| { let t = Instant::now(); last = work(); t.elapsed().as_secs_f64() * 1000.0 }).collect();
    times.sort_by(f64::total_cmp);
    (times[n / 2], times[(n * 95 / 100).min(n - 1)], last)
}
fn main() {
    let mut files: Vec<_> = std::fs::read_dir(std::env::args().nth(1).unwrap()).unwrap().map(|f| f.unwrap().path()).collect();
    files.sort();
    for path in files {
        let bytes = std::fs::read(&path).unwrap();
        let name = path.file_name().unwrap().to_string_lossy().into_owned();
        let n = 15;
        let (hash, _, _) = time(n, || sha2::Sha256::digest(&bytes));
        let (decode, _, _) = time(n, || image::load_from_memory(&bytes).unwrap());
        let (a, ap, x) = time(n, || encode(&plain(&bytes).resize(384, 384, FilterType::Triangle), 80));
        let (b, bp, y) = time(n, || encode(&two_step(plain(&bytes), 384), 80));
        println!("{name} in={} sha256={hash:.2} decode={decode:.1} | full+triangle p50={a:.1} p95={ap:.1} out={} | full+thumb+triangle p50={b:.1} p95={bp:.1} out={}", bytes.len(), x.len(), y.len());
        if image::guess_format(&bytes).unwrap() == ImageFormat::Jpeg {
            let (d, _, raw) = time(n, || scaled(&bytes, 384));
            let (c, cp, z) = time(n, || encode(&scaled(&bytes, 384).resize(384, 384, FilterType::Triangle), 80));
            let small = scaled(&bytes, 384).resize(384, 384, FilterType::Triangle);
            let (e, _, w) = time(n, || encode(&small.resize(96, 96, FilterType::Triangle), 80));
            println!("    scaled decode={d:.1} to {}x{} | scaled+triangle p50={c:.1} p95={cp:.1} out={} | extra 96 from 384 {e:.2} out={}", raw.width(), raw.height(), z.len(), w.len());
        }
    }
}
