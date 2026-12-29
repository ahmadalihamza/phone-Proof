#let doc = json(bytes(sys.inputs.document))
#set document(title: doc.title, author: "PhoneProof PK")
#let ink = rgb("#123c36")
#let muted = rgb("#46665d")
#let tint = rgb("#e7f0ec")
#set page(paper: "a4", margin: (x: 36pt, top: 40pt, bottom: 44pt), footer: [
  #set text(size: 8pt, fill: muted)
  PhoneProof PK  /  #doc.reference #h(1fr) #context counter(page).display("1 / 1", both: true)
])
#set text(font: "Libertinus Serif", size: 10pt, fill: rgb("#162e28"), ligatures: false, hyphenate: false)
#set par(leading: 3pt, spacing: 6pt)
#for item in doc.blocks {
  let (style, value) = item
  if style == "table" or style == "categories" or style == "receipt" {
    let receipt = style == "receipt"
    let cols = if receipt { (1fr, 3fr) } else if style == "categories" { (3fr, 1fr, 1fr, 1fr) } else { (46%, 19%, 35%) }
    set text(size: if receipt { 10pt } else { 8.5pt })
    table(columns: cols, inset: 5pt, stroke: none,
      fill: (x,y) => if (receipt and x == 0) or (not receipt and y == 0) { tint }
        else if calc.odd(y) { rgb("#f6f9f8") },
      table.header(..value.first().map(v => text(weight: "bold", v))),
      ..value.slice(1).flatten().map(v => text(v)))
  } else if style == "verify" {
    block(breakable: false, width: 100%)[
      #text(size: 14pt, weight: "bold", fill: ink)[Verify this report]
      #v(5pt)
      #grid(columns: (108pt, 1fr), gutter: 12pt,
        image(bytes(doc.qr), format: "png", alt: "Public verification QR"),
        { set text(size: 8.5pt); for line in value { par(text(line)) } })
    ]
  } else if style == "SmallText" {
    par(text(size: 8.5pt, fill: muted, value))
  } else if style == "BodyText" {
    par(text(value))
  } else {
    let sizes = (Title: 21pt, Heading1: 17pt, Heading2: 13pt, Heading3: 11pt)
    block(sticky: true, above: 9pt, below: 5pt, text(size: sizes.at(style), weight: "bold", fill: ink, value))
  }
}
