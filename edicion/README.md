# Video UGC: soporte de pared para casco y traje

Este script hace todo el montaje: cortes a ritmo, textos, color, diseño sonoro y exportación.
Para cambiar cualquier cosa (textos, tiempos, tipografía, niveles), se edita `render.py` y se vuelve a renderizar (tarda unos 2,5 minutos).

```bash
pip install librosa pyloudnorm pillow scipy numpy   # además de ffmpeg 6.x
python3 edicion/render.py --material <carpeta_material> --out salida/
python3 edicion/render.py --material <carpeta_material> --out salida/ --font /ruta/Clarify-EB.otf   # con la fuente original
```

Salidas:
- `UGC_soporte_casco_9x16.mp4`: versión final, con música.
- `UGC_soporte_casco_9x16_sin_musica.mp4`: la misma edición con solo efectos y sonido directo, para montar encima la versión licenciada de la canción.
- `UGC_soporte_casco_9x16_timeline.json`: tiempos reales de cada corte.

## Material esperado (carpeta "UGC" de Drive, renombrada)

| Archivo local | Origen en Drive |
|---|---|
| `largo_78AB1AB3.mov` | `copy_78AB1AB3-….mov` (video largo: mesa + llave / casco al soporte / traje / plano final) |
| `02-Fijacion-lateral.mp4` | igual |
| `03-Gancho-en-uso.mp4` | igual |
| `cancion_screenrec.mp4` | `Canción/ScreenRecording_….mp4` |
| `fotos/<8 primeros caracteres>.png` | las 7 fotos PNG del producto (`21D3CC6E-….png`, etc.) |

## Línea de tiempo final (94,9 BPM, 1 pulso = 0,632 s, 14,23 s en total)

| # | Tiempo | Pulsos | Fuente (entrada) | Texto | Sincronía |
|---|---|---|---|---|---|
| 1 | 0,00–1,57 | 0–2,5 | largo 0,00 s | Lo que todo biker necesita | La llave cae sobre el pulso 1. La cola estática va a 0,73x (interpolada) para dar tiempo de lectura. |
| 2 | 1,57–3,80 | 2,5–6 | 7 fotos, ~0,31 s cada una | (sin texto) | Un corte seco y un obturador en cada corchea. |
| 3 | 3,80–5,70 | 6–9 | 02-Fijacion 1,00 s | Fijación a la pared. | Entra en bombo. |
| 4 | 5,70–8,23 | 9–13 | largo 1,73 s | Tu casco, en su sitio. | El contacto del casco (2,99 s del original) cae en el pulso 11. |
| 5 | 8,23–10,13 | 13–16 | 03-Gancho 0,13 s | Y tu traje también. | La cinta toca el gancho en el pulso 14. Se congela 1 fotograma al final. |
| 6 | 10,13–14,23 | 16–22,5 | largo 8,20 s | Cartel blanco: "Todo en un solo sitio." + 20$ | Entra en bombo. La música se funde en los últimos 0,75 s. |

## Decisiones

- **Texto original del plano final:** aparece de golpe en t=9,333 s del video largo (glifos en x 317–761, y 1479–1609). El cartel blanco (x 229–849, y 1436–1652) lo tapa con al menos 34 px de margen, desde el primer fotograma del plano hasta el último y sin animación. Se comprobó fotograma a fotograma.
- **Textos:** estilo Snapchat, con barra negra al 75 % de lado a lado, bordes redondeados de 14 px, texto blanco de 60 px centrado en y=1290 (zona segura de Instagram). Aparecen y desaparecen con el corte, sin animación.
- **Tipografía:** la carpeta FUENTE solo trae un video de muestra, no el archivo. Clarify Extra Bold es de pago (YWFT Clarify), así que se usa **Inter Display ExtraBold**, una neogrotesca muy parecida. Con `--font` se cambia por el .otf de Clarify-EB.
- **Fotos:** el producto queda centrado, con el mismo tamaño visual, y el fondo de estudio se prolonga hasta 9:16 sin recortar el producto. El orden alterna ángulos y termina de perfil para enlazar con el plano de fijación.
- **Sonido:** llave, casco y gancho usan el sonido directo de las tomas, reforzado con efectos sintetizados sutiles (golpe suave en el casco, roce del traje, clic del gancho). El obturador también es sintetizado. No hay voz en off. Mezcla a -14 LUFS con pico de -1,6 dBFS.
- **Color:** todo el etalonaje es en RGB con conversiones BT.709 explícitas. Hay curva S suave con negros más definidos, +4 % de saturación global y +10 % en rojos y azules.
- **Exportación:** H.264 High en 2 pasadas, 1080×1920, 30 fps, ~18,7 Mbps, AAC 320 kbps a 48 kHz, etiquetado BT.709, faststart.

## Música: licencia

El archivo de la carpeta "Canción" es una grabación de pantalla del video oficial de YouTube. **No es una versión autorizada para uso comercial.** La versión con música sirve para aprobar el montaje. Para publicar el anuncio hay que usar la versión sin música con la canción licenciada encima. La edición empieza en el pulso 0 de la canción (2,951 s de la grabación), así que con la pista licenciada solo hace falta alinear ese primer bombo con el fotograma 0.
