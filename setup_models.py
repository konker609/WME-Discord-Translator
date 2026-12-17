import os
os.environ['ARGOS_DEVICE_TYPE']='cpu'
os.environ['ARGOS_CHUNK_TYPE']='MINISBD'
os.environ['ARGOS_MODEL_PROVIDER']='OPENNMT'
from argostranslate import package, translate
pairs={('en','es'),('es','en')}
installed={(p.from_code,p.to_code) for p in package.get_installed_packages()}
missing=pairs-installed
if missing:
    package.update_package_index()
    available=package.get_available_packages()
    for src,dst in sorted(missing):
        print(f'Descargando modelo {src} -> {dst}...',flush=True)
        model=next((p for p in available if (p.from_code,p.to_code)==(src,dst)),None)
        if model is None: raise RuntimeError(f'Modelo no disponible: {src}-{dst}')
        package.install_from_path(model.download())
print('Prueba EN -> ES:',translate.translate('Hello, how are you?','en','es'))
print('Prueba ES -> EN:',translate.translate('Hola, muchas gracias.','es','en'))
print('Modelos preparados.')
