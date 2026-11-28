import unicodedata


def clean_text(value):
    if value is None:
        return ""
    if isinstance(value, float) and value == int(value):
        value = int(value)
    text = str(value).strip()
    out = []
    prev_space = False
    for ch in text:
        if ch.isspace():
            if not prev_space:
                out.append(" ")
            prev_space = True
        else:
            out.append(ch)
            prev_space = False
    return "".join(out)


def norm_key(text):
    decomposed = unicodedata.normalize("NFD", text.lower())
    out = []
    for ch in decomposed:
        if unicodedata.category(ch) != "Mn":
            out.append(ch)
    return "".join(out)


class PostalRecord:
    __slots__ = (
        "cp", "colonia", "tipo", "municipio", "estado", "ciudad", "zona",
        "colonia_key", "municipio_key", "estado_key",
    )

    def __init__(self, cp, colonia, tipo="", municipio="", estado="", ciudad="", zona=""):
        cp = clean_text(cp)
        self.cp = cp.zfill(5) if cp else ""
        self.colonia = clean_text(colonia)
        self.tipo = clean_text(tipo)
        self.municipio = clean_text(municipio)
        self.estado = clean_text(estado)
        self.ciudad = clean_text(ciudad)
        self.zona = clean_text(zona)
        self.colonia_key = norm_key(self.colonia)
        self.municipio_key = norm_key(self.municipio)
        self.estado_key = norm_key(self.estado)

    @staticmethod
    def from_row(row):
        # Orden de columnas de CPdescarga.xls:
        # 0 d_codigo, 1 d_asenta, 2 d_tipo_asenta, 3 D_mnpio, 4 d_estado, 5 d_ciudad, 13 d_zona
        return PostalRecord(row[0], row[1], row[2], row[3], row[4], row[5], row[13])

    def cp_int(self):
        return int(self.cp) if self.cp.isdigit() else -1

    def is_valid(self):
        return self.cp != "" and self.colonia != "" and self.municipio != "" and self.estado != ""

    def __eq__(self, other):
        if not isinstance(other, PostalRecord):
            return False
        return (self.cp == other.cp and self.colonia == other.colonia
                and self.municipio == other.municipio and self.estado == other.estado)

    def __hash__(self):
        return hash((self.cp, self.colonia, self.municipio, self.estado))

    def __repr__(self):
        return "PostalRecord(%s, %s, %s, %s)" % (self.cp, self.colonia, self.municipio, self.estado)
