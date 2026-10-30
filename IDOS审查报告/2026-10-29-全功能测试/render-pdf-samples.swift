import Foundation
import AppKit
import PDFKit
let args = CommandLine.arguments
guard args.count == 3, let doc = PDFDocument(url: URL(fileURLWithPath: args[1])) else { fatalError("PDF input unavailable") }
for index in [0, doc.pageCount / 2, doc.pageCount - 1] {
 guard let page = doc.page(at: index) else { continue }
 let image = page.thumbnail(of: NSSize(width: 1200, height: 1600), for: .mediaBox)
 guard let tiff = image.tiffRepresentation, let bitmap = NSBitmapImageRep(data: tiff), let png = bitmap.representation(using: .png, properties: [:]) else { fatalError("PDF render failed") }
 try png.write(to: URL(fileURLWithPath: args[2] + "-page-" + String(index + 1) + ".png"))
}
