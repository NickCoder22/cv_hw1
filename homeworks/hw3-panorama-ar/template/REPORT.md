# HW3 — отчёт

**Зинович Никита.** Ubuntu 25.04 x86-64, Intel Core i7-13700H, Python 3.13.3, `opencv-contrib-python` 4.14.0.94, NumPy 2.5.3, pytest 8.4.2. Seed RANSAC — `0`.

## Панорама

| Серия | Исходники | Свой стичер | OpenCV Stitcher (`PANORAMA`) |
|---|---|---|---|
| Основная, поворот камеры в атриуме | [Четыре кадра 1280×960](data/panorama/) | [1280×960](out/panorama.png) | [2266×954](out/panorama_stitcher.png) |
| Параллакс, боковое смещение камеры перед книгой | [Четыре кадра 1280×960](data/parallax/) | [2218×1240](out/parallax.png) | [1984×1020](out/parallax_stitcher.png) |

| Пара (источник → назначение) | Детектор / ratio / порог, px | Матчи | Инлаеры, % | Средняя ошибка инлаеров, px |
|---|---|---:|---:|---:|
| Основная 02 → 01 | SIFT / 0,75 / 3 | 338 | 39,64 | 0,0012 |
| Основная 03 → 02 | SIFT / 0,75 / 3 | 433 | 54,73 | 1,2185 |
| Основная 04 → 03 | SIFT / 0,75 / 3 | 1063 | 52,49 | 1,2712 |
| Параллакс 02 → 01 | SIFT / 0,75 / 3 | 406 | 52,22 | 0,3417 |
| Параллакс 03 → 02 | SIFT / 0,75 / 3 | 414 | 52,90 | 0,3832 |
| Параллакс 04 → 03 | SIFT / 0,75 / 3 | 328 | 54,88 | 0,5283 |

SIFT/L2 устойчив к повороту и изменению масштаба. Ratio 0,75 требует, чтобы первый сосед был заметно ближе второго, а порог 3 px допускает небольшую погрешность локализации. Соседние H перемножаются в направлении к первому кадру. Холст и его сдвиг определяются по проекциям углов. Маски переносятся отдельно от цвета, поэтому чёрные пиксели учитываются. Feathering взвешивает пиксели по расстоянию до края маски и смягчает переходы при корректном совмещении.

В основной серии для пары 02 → 01 у 133 из 134 инлаеров одна и та же точка назначения на перилах. Оценённая H сжимает все четыре угла кадра 02 почти в одну точку. Этим объясняются малая ошибка и холст размером с первый кадр. Справа потеряна часть атриума, у верхних окон виден наложенный контур. Stitcher сохраняет охват всех кадров, переходы на перилах визуально плавные.

В серии с параллаксом на своей панораме совмещается обложка, а ручки и таблички шкафов двоятся. При смещении камеры ближняя книга и дальние шкафы имеют разный сдвиг, поэтому одна H не совмещает обе глубины. Stitcher уменьшает двоение, но оставляет разрыв контура шкафа справа, над книгой.

**Контроль DLT.** На точных парах `../sample_data/case{1,2,3}/correspondences.json` команда `dlt-check` дала норму Фробениуса разности с `cv2.findHomography(method=0)` **5,418 × 10⁻¹⁵** для каждого файла после нормировки по H[2,2]. Допуск 10⁻⁶ выполнен. Нормализация Хартли центрирует точки и приводит их среднее расстояние от центра к √2, улучшая обусловленность системы для SVD.

## AR

Входные файлы — [видео](data/ar/input.mp4), [опорная обложка](data/ar/reference.jpg), [текстура](data/ar/texture.png). Выход записывался в MP4 без окна. FPS включает чтение, сопоставление, оценку H, наложение и запись.

| Результат | Разрешение и длина | Alpha | FPS всего цикла | Срабатывания `tracked`, % | RMS углов, px |
|---|---|---:|---:|---:|---:|
| [Без сглаживания](out/ar_alpha1.mp4) | 1280×576, 699 кадров, 23,61 с | 1 | 6,55 | 100 (699/699) | 1,077 |
| [Со сглаживанием](out/ar_alpha04.mp4) | 1280×576, 699 кадров, 23,61 с | 0,4 | 6,90 | 100 (699/699) | 0,821 |

RMS — среднеквадратичная длина межкадрового смещения четырёх проекций углов на кадрах 106–165 (60 кадров, ≈2,03 с). Книга неподвижна, ракурс почти постоянен. Сглаживание снизило RMS на 23,7%. При равномерном движении EMA с alpha 0,4 даёт расчётную задержку 1,5 кадра (≈51 мс видео).

При визуальной проверке каждого 30-го кадра, начиная с первого, наложение совпало с обложкой в 18 из 24 кадров (75%) в обеих версиях. `tracked` учитывает ложные срабатывания. Например, в кадре 541 книга вне кадра, но RANSAC принял 64 из 210 матчей, и текстура видна на фоне. При `ValueError` код сбрасывает предыдущую H и пропускает наложение. В этом ролике при уходе цели ложная H прошла проверку.

## Воспроизведение

Одна настройка для проверки — SIFT/L2, kNN=2, ratio 0,75, порог 3 px, seed 0. RANSAC выполняет 500 итераций для панорамы и 150 для AR. Панорама использует feathering, AR — alpha 0,4 и непрозрачность 0,8. Alpha 1 использована для контрольного прогона. В тестах **13 прошли, 1 упал** (`test_features_and_geometry[orb]`). ORB дал H[0,2] = −118,55 вместо −120 при допуске 1 px.

Команды из `homeworks/hw3-panorama-ar/template` в окружении с `requirements.txt`.

```bash
export OPENCV_FOR_THREADS_NUM=4 OPENBLAS_NUM_THREADS=1
python -m pytest tests -q
for case in case1 case2 case3; do
  python panorama.py dlt-check "../sample_data/$case/correspondences.json"
done
python panorama.py panorama data/panorama/{01,02,03,04}.jpg -o out/panorama.png --detector sift --seed 0
python panorama.py panorama data/parallax/{01,02,03,04}.jpg -o out/parallax.png --detector sift --seed 0
python panorama.py ar data/ar/reference.jpg data/ar/texture.png --source data/ar/input.mp4 --alpha 1 -o out/ar_alpha1.mp4
python panorama.py ar data/ar/reference.jpg data/ar/texture.png --source data/ar/input.mp4 --alpha 0.4 -o out/ar_alpha04.mp4
python panorama.py panorama ../sample_data/case1/frame{0,1,2,3}.png -o out/sample_case1_panorama.png
python panorama.py ar ../sample_data/case1/reference.png ../sample_data/case1/texture.png --source ../sample_data/case1/clip.mp4 -o out/sample_case1_ar.mp4
```

| Команда | Вход | Метод | Выход | Критерий оценки |
|---|---|---|---|---|
| `export` | Лимиты потоков 4 и 1 | Настройка OpenCV и OpenBLAS | Переменные окружения | Одинаковые лимиты для обоих замеров FPS |
| `pytest` | `panorama.py`, `tests/`, `../sample_data/` | Автономные тесты | Число пройденных и упавших тестов, код завершения | Все тесты проходят, код 0 |
| `dlt-check`, `case1`–`case3` | JSON с точными парами `src`, `dst` | Нормализованный DLT и `findHomography(method=0)` | JSON с нормой Фробениуса и признаком прохождения | Норма < 10⁻⁶ после нормировки H |
| `panorama` → `panorama.png` | 4 кадра атриума в порядке съёмки | SIFT, kNN с ratio test, DLT/RANSAC, feathering | PNG и JSON с размером холста, матчами, долей инлаеров и средней ошибкой | Охват сцены и швы в сравнении со Stitcher, статистика по парам |
| `panorama` → `parallax.png` | 4 кадра при боковом смещении камеры | SIFT, kNN с ratio test, DLT/RANSAC, feathering | PNG и JSON с размером холста, матчами, долей инлаеров и средней ошибкой | Двоение книги и фона в сравнении со Stitcher, статистика по парам |
| `ar` → `ar_alpha1.mp4` | Опорная обложка, текстура, `input.mp4` | SIFT и DLT/RANSAC, наложение текстуры при alpha=1 | MP4 и JSON с числом кадров, `tracked` и FPS | Полнота записи, совмещение с обложкой, ложные срабатывания, FPS |
| `ar` → `ar_alpha04.mp4` | Те же обложка, текстура и видео | SIFT и DLT/RANSAC, EMA углов при alpha=0,4, наложение текстуры | MP4 и JSON с числом кадров, `tracked` и FPS | Совмещение и потеря цели, FPS и RMS относительно alpha=1 |
| `panorama` → `sample_case1_panorama.png` | 4 синтетических кадра `case1` | SIFT, kNN с ratio test, DLT/RANSAC, feathering | PNG и JSON с размером холста и статистикой по парам | Геометрия холста по эталону, инлаеры > 80%, средняя ошибка < 1 px |
| `ar` → `sample_case1_ar.mp4` | Опора, текстура и ролик `case1` | SIFT и DLT/RANSAC, EMA углов при alpha=0,4, наложение текстуры | MP4 и JSON с числом кадров, `tracked` и FPS | Обработаны все 12 кадров, опора найдена хотя бы на 10 |
| `python -` (Stitcher) | Обе серии по 4 кадра | OpenCV Stitcher в режиме `PANORAMA` | Два PNG `*_stitcher.png` или ошибка со статусом | Статус `OK`, визуальное сравнение охвата, швов и двоения |
| `python -` (RMS) | Обложка, кадры 1–165 `input.mp4` | Проекция четырёх углов при alpha=1 и alpha=0,4, RMS смещений на кадрах 106–165 | Две величины RMS в пикселях | Меньшее RMS соответствует меньшему межкадровому дрожанию |

<details>
<summary>Команда для сравнения со Stitcher и расчёта RMS</summary>

```bash
python - <<'PY'
import cv2
import numpy as np
import panorama as p

for series in ('panorama', 'parallax'):
    images = [p.read_image(f'data/{series}/{i:02d}.jpg') for i in range(1, 5)]
    cv2.setRNGSeed(0)
    status, stitched = cv2.Stitcher_create(cv2.Stitcher_PANORAMA).stitch(images)
    assert status == cv2.Stitcher_OK, (series, status)
    p.write_image(f'out/{series}_stitcher.png', stitched)

cap = cv2.VideoCapture('data/ar/input.mp4')
ref = p.read_image('data/ar/reference.jpg')
corners = p.image_corners(ref)
previous = None
raw, smooth = [], []
for i in range(1, 166):
    ok, frame = cap.read()
    assert ok, i
    a, b = p.match_points(ref, frame)
    H, _ = p.ransac_homography(a, b, iterations=150)
    previous = p.smooth_homography(previous, H, corners, 0.4)
    if i >= 106:
        raw.append(p.project(corners, H))
        smooth.append(p.project(corners, previous))
cap.release()
for alpha, points in [(1, raw), (0.4, smooth)]:
    steps = np.diff(points, axis=0)
    print(alpha, np.sqrt(np.mean(np.sum(steps**2, axis=2))))
PY
```

</details>

Съёмка и текстура лежат в `data/`, автономные синтетические примеры курса — в `../sample_data/`, результаты — в `out/`. Каталог `out/` исключён из Git и прикладывается отдельно при сдаче.
