"""Utilidades compartidas de normalización de texto y cotejo de evidencia."""
import unicodedata


def colapsar_espacios(texto):
    """Colapsa espacios consecutivos y saltos de línea a un único espacio."""
    if not isinstance(texto, str):
        return ''
    return ' '.join(texto.split())


def normalizar_busqueda(texto):
    """Minúsculas, sin tildes y con espacios colapsados para cotejo léxico."""
    limpio = colapsar_espacios(texto).casefold()
    return ''.join(c for c in unicodedata.normalize('NFD', limpio)
                   if unicodedata.category(c) != 'Mn')


def evidencia_en_descripcion(evidencia, descripcion, minimo=1):
    """Comprueba que la evidencia aparezca literalmente en la descripción, tolerando saltos de línea/espacios."""
    ev = colapsar_espacios(evidencia).casefold()
    desc = colapsar_espacios(descripcion).casefold()
    return len(ev) >= minimo and ev in desc
