# pandas 3 stocke les textes en Arrow par défaut : lecture élément par élément ~2-3 fois plus lente ; le jeu lit surtout ligne par ligne.
try:
    import warnings as _w
    import pandas as _pd
    with _w.catch_warnings():
        _w.simplefilter("ignore")
        _pd.options.future.infer_string = False
except Exception:
    pass
