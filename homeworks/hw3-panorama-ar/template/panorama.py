# -*- coding: utf-8 -*-
"""ДЗ: шаблон. Заполните TODO; команды и контракт — в README.md."""
import argparse
import json
import time
from pathlib import Path

import cv2
import numpy as np


def read_image(path):
    image = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError('Не удалось прочитать изображение: ' + str(path))
    return image


def write_image(path, image):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    ok, encoded = cv2.imencode(path.suffix, image)
    if not ok:
        raise ValueError('Ошибка кодирования: ' + str(path))
    encoded.tofile(path)


def normalize_points(points):
    """Нормализация Хартли: центроид 0, среднее расстояние sqrt(2)."""
    # центроид, масштаб, матрица T, преобразованные точки
    points = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    if len(points) == 0 or not np.isfinite(points).all():
        raise ValueError('Нужны конечные координаты точек')

    centroid = points.mean(axis=0)
    centered = points - centroid
    mean_distance = np.linalg.norm(centered, axis=1).mean()
    if mean_distance == 0 or not np.isfinite(mean_distance):
        raise ValueError('Невозможно нормализовать совпадающие точки')

    scale = np.sqrt(2) / mean_distance
    transform = np.array([[scale, 0, -scale * centroid[0]],
                          [0, scale, -scale * centroid[1]],
                          [0, 0, 1]])
    return centered * scale, transform
    raise NotImplementedError("TODO 1")


def dlt(src, dst):
    """Нормализованный DLT; H отображает src в dst, H[2,2]=1."""
    # A, SVD, денормализация; проверить ранг
    src = np.asarray(src, dtype=np.float64).reshape(-1, 2)
    dst = np.asarray(dst, dtype=np.float64).reshape(-1, 2)
    if len(src) != len(dst) or len(src) < 4:
        raise ValueError('Для DLT нужны как минимум четыре пары точек')

    src, src_transform = normalize_points(src)
    dst, dst_transform = normalize_points(dst)
    homogeneous_src = np.column_stack((src, np.ones(len(src))))
    system = np.zeros((2 * len(src), 9))
    system[0::2, :3] = homogeneous_src
    system[1::2, 3:6] = homogeneous_src
    system[0::2, 6:] = -dst[:, 0, None] * homogeneous_src
    system[1::2, 6:] = -dst[:, 1, None] * homogeneous_src

    # Для матрицы 8×9 нужен девятый правый сингулярный вектор.
    _, singular_values, right_vectors = np.linalg.svd(system, full_matrices=len(src) == 4)
    tolerance = np.finfo(system.dtype).eps * max(system.shape) * singular_values[0]
    if singular_values[7] <= tolerance:
        raise ValueError('Вырожденная система DLT')

    normalized = right_vectors[-1].reshape(3, 3)
    if np.linalg.matrix_rank(normalized) < 3:
        raise ValueError('Вырожденная гомография')
    H = np.linalg.inv(dst_transform) @ normalized @ src_transform
    if H[2, 2] == 0:
        raise ValueError('Невозможно нормировать гомографию по H[2,2]')
    return H / H[2, 2]
    raise NotImplementedError("TODO 2")


def project(points, H):
    points = np.asarray(points, np.float64).reshape(-1, 2)
    q = np.column_stack([points, np.ones(len(points))]) @ np.asarray(H).T
    valid = np.abs(q[:, 2]) > 1e-12
    out = np.full((len(points), 2), np.inf)
    out[valid] = q[valid, :2] / q[valid, 2:3]
    return out


def ransac_homography(src, dst, threshold=3.0, iterations=500, seed=0):
    """Свой цикл RANSAC, свой DLT, маска инлаеров в исходном порядке."""
    # выборка 4, ошибка репроекции, лучшая маска, уточнение
    src = np.asarray(src, dtype=np.float64).reshape(-1, 2)
    dst = np.asarray(dst, dtype=np.float64).reshape(-1, 2)
    if len(src) != len(dst) or len(src) < 4:
        raise ValueError('Для RANSAC нужны как минимум четыре пары точек')
    if not np.isfinite(src).all() or not np.isfinite(dst).all():
        raise ValueError('Координаты соответствий должны быть конечными')
    if not np.isfinite(threshold) or threshold <= 0 or iterations < 1:
        raise ValueError('Порог и число итераций должны быть положительными')

    rng = np.random.default_rng(seed)
    best_H, best_mask = None, None
    best_count, best_error = 0, np.inf
    for _ in range(iterations):
        sample = rng.choice(len(src), size=4, replace=False)
        try:
            candidate = dlt(src[sample], dst[sample])
        except ValueError:
            continue

        errors = np.linalg.norm(project(src, candidate) - dst, axis=1)
        mask = errors <= threshold
        count = np.count_nonzero(mask)
        if count < 4:
            continue
        error = errors[mask].sum()
        if count > best_count or (count == best_count and error < best_error):
            best_H, best_mask = candidate, mask
            best_count, best_error = count, error

    if best_H is None:
        raise ValueError('RANSAC не нашёл гомографию с четырьмя инлаерами')

    try:
        refined = dlt(src[best_mask], dst[best_mask])
    except ValueError:
        return best_H, best_mask
    errors = np.linalg.norm(project(src, refined) - dst, axis=1)
    refined_mask = errors <= threshold
    if np.count_nonzero(refined_mask) < 4:
        return best_H, best_mask
    return refined, refined_mask
    raise NotImplementedError("TODO 3")


def match_points(image1, image2, detector='sift', ratio=0.75):
    """SIFT/ORB и ratio test; вернуть две согласованные Nx2 матрицы."""
    # детектор, подходящая норма, knnMatch и ratio test
    if detector == 'sift':
        extractor, norm = cv2.SIFT_create(), cv2.NORM_L2
    elif detector == 'orb':
        extractor, norm = cv2.ORB_create(), cv2.NORM_HAMMING
    else:
        raise ValueError(f'Неизвестный детектор: {detector}')

    points1, descriptors1 = extractor.detectAndCompute(image1, None)
    points2, descriptors2 = extractor.detectAndCompute(image2, None)
    if (descriptors1 is None or len(descriptors1) == 0
            or descriptors2 is None or len(descriptors2) == 0):
        raise ValueError('На одном из изображений нет дескрипторов')

    neighbors = cv2.BFMatcher(norm).knnMatch(descriptors1, descriptors2, k=2)
    matches = [pair[0] for pair in neighbors
               if len(pair) == 2 and pair[0].distance < ratio * pair[1].distance]
    src = np.array([points1[match.queryIdx].pt for match in matches], dtype=np.float64)
    dst = np.array([points2[match.trainIdx].pt for match in matches], dtype=np.float64)
    return src.reshape(-1, 2), dst.reshape(-1, 2)
    raise NotImplementedError("TODO 4")


def image_corners(image):
    h, w = image.shape[:2]
    return np.float64([[0, 0], [w-1, 0], [w-1, h-1], [0, h-1]])


def feather_blend(images, transforms):
    """H_i: кадр i → система первого кадра; чёрный цвет не означает пустоту."""
    # общий холст, сдвиг, маски покрытия и взвешенная сумма
    if len(images) == 0 or len(images) != len(transforms):
        raise ValueError('Для каждого изображения нужна гомография')

    corners = np.vstack([project(image_corners(image), H)
                         for image, H in zip(images, transforms)])
    if not np.isfinite(corners).all():
        raise ValueError('Проекция углов панорамы должна быть конечной')
    left, top = np.floor(corners.min(axis=0)).astype(int)
    right, bottom = np.ceil(corners.max(axis=0)).astype(int)
    width, height = int(right - left + 1), int(bottom - top + 1)
    shift = np.array([[1, 0, -left], [0, 1, -top], [0, 0, 1]], dtype=np.float64)

    image_shape = (height, width) + images[0].shape[2:]
    weighted_sum = np.zeros(image_shape, dtype=np.float32)
    total_weight = np.zeros((height, width), dtype=np.float32)
    for image, H in zip(images, transforms):
        warp = shift @ H
        warped = cv2.warpPerspective(image, warp, (width, height),
                                     borderMode=cv2.BORDER_REPLICATE)
        source_mask = np.ones(image.shape[:2], dtype=np.uint8)
        coverage = cv2.warpPerspective(source_mask, warp, (width, height),
                                       flags=cv2.INTER_NEAREST)
        # Нулевая рамка задаёт границу и там, где маска доходит до края холста.
        padded = np.pad(coverage, 1)
        weights = cv2.distanceTransform(padded, cv2.DIST_L2, 3)[1:-1, 1:-1]
        total_weight += weights
        if weighted_sum.ndim == 3:
            weights = weights[:, :, None]
        weighted_sum += warped * weights

    if weighted_sum.ndim == 3:
        total_weight = total_weight[:, :, None]
    np.divide(weighted_sum, total_weight, out=weighted_sum, where=total_weight > 0)
    np.rint(weighted_sum, out=weighted_sum)
    np.clip(weighted_sum, 0, 255, out=weighted_sum)
    return weighted_sum.astype(np.uint8), shift
    raise NotImplementedError("TODO 5")


def smooth_homography(previous, current, corners, alpha=0.4):
    """EMA проекций углов: alpha=1 означает текущий кадр без сглаживания."""
    # сгладить углы, затем восстановить H своим DLT
    if not 0 <= alpha <= 1:
        raise ValueError('alpha должен лежать в диапазоне [0, 1]')
    if previous is None or alpha == 1:
        return current
    if alpha == 0:
        return previous

    previous_corners = project(corners, previous)
    current_corners = project(corners, current)
    smoothed_corners = (1 - alpha) * previous_corners + alpha * current_corners
    return dlt(corners, smoothed_corners)
    raise NotImplementedError("TODO 6")


def overlay(frame, texture, H, opacity=0.8):
    """H переводит углы texture в координаты кадра."""
    # варп текстуры и отдельной маски, альфа-композитинг
    if not 0 <= opacity <= 1:
        raise ValueError('opacity должен лежать в диапазоне [0, 1]')

    height, width = frame.shape[:2]
    warped = cv2.warpPerspective(texture, H, (width, height),
                                 borderMode=cv2.BORDER_REPLICATE)
    source_mask = np.ones(texture.shape[:2], dtype=np.uint8)
    coverage = cv2.warpPerspective(source_mask, H, (width, height),
                                   flags=cv2.INTER_NEAREST).astype(bool)

    result = frame.copy()
    combined = (1 - opacity) * frame[coverage] + opacity * warped[coverage]
    result[coverage] = np.rint(combined).astype(frame.dtype)
    return result
    raise NotImplementedError("TODO 7")


def stitch(images, detector='sift', ratio=0.75, seed=0):
    transforms, reports = [np.eye(3)], []
    for i in range(1, len(images)):
        a, b = match_points(images[i], images[i-1], detector, ratio)
        H, mask = ransac_homography(a, b, seed=seed)
        transforms.append(transforms[-1] @ H)
        error = np.linalg.norm(project(a[mask], H) - b[mask], axis=1).mean()
        reports.append(dict(pair=[i, i-1], matches=len(a), inlier_ratio=float(mask.mean()),
                            reprojection_px=float(error)))
    panorama, _ = feather_blend(images, transforms)
    return panorama, reports


def ar_video(reference, texture, source, output=None, detector='sift', alpha=0.4, display=False):
    source = int(source) if str(source).isdigit() else str(source)
    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        raise ValueError('Не удалось открыть видео/камеру')
    writer, previous, count, tracked = None, None, 0, 0
    started = time.perf_counter()
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            count += 1
            try:
                a, b = match_points(reference, frame, detector)
                H, _ = ransac_homography(a, b, iterations=150)
                previous = smooth_homography(previous, H, image_corners(reference), alpha)
                # Текстура масштабируется в размер опорного изображения.
                tex = cv2.resize(texture, (reference.shape[1], reference.shape[0]))
                frame = overlay(frame, tex, previous)
                tracked += 1
            except ValueError:
                previous = None  # При потере цели старую H не рисуем.
            if output:
                if writer is None:
                    Path(output).parent.mkdir(parents=True, exist_ok=True)
                    fps = cap.get(cv2.CAP_PROP_FPS) or 15
                    writer = cv2.VideoWriter(str(output), cv2.VideoWriter_fourcc(*'mp4v'),
                                             fps, (frame.shape[1], frame.shape[0]))
                    if not writer.isOpened():
                        raise ValueError('Не удалось открыть выходное видео')
                writer.write(frame)
            if display:
                cv2.imshow('AR: Esc = выход', frame)
                if cv2.waitKey(1) == 27:
                    break
    finally:
        cap.release()
        if writer is not None:
            writer.release()
        if display:
            cv2.destroyAllWindows()
    elapsed = time.perf_counter() - started
    if not count:
        raise ValueError('Видео не содержит кадров')
    return dict(frames=count, tracked=tracked, fps=count / elapsed)


def main():
    parser = argparse.ArgumentParser(description='HW3: панорама и AR')
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('panorama')
    p.add_argument('images', nargs='+')
    p.add_argument('-o', '--output', required=True)
    p.add_argument('--detector', choices=['sift', 'orb'], default='sift')
    p.add_argument('--seed', type=int, default=0)
    p = sub.add_parser('dlt-check')
    p.add_argument('correspondences', help='JSON: src, dst (точные пары)')
    p = sub.add_parser('ar')
    p.add_argument('reference')
    p.add_argument('texture')
    p.add_argument('--source', required=True)
    p.add_argument('-o', '--output')
    p.add_argument('--alpha', type=float, default=0.4)
    p.add_argument('--display', action='store_true')
    args = parser.parse_args()
    if args.command == 'panorama':
        image, report = stitch([read_image(p) for p in args.images], args.detector, seed=args.seed)
        write_image(args.output, image)
        result = dict(shape=list(image.shape), pairs=report)
    elif args.command == 'dlt-check':
        data = json.loads(Path(args.correspondences).read_text(encoding='utf-8'))
        src, dst = np.float64(data['src']), np.float64(data['dst'])
        mine = dlt(src, dst)
        library, _ = cv2.findHomography(src, dst, method=0)
        delta = float(np.linalg.norm(mine / mine[2, 2] - library / library[2, 2]))
        result = dict(frobenius=delta, passed=delta < 1e-6)
    else:
        result = ar_video(read_image(args.reference), read_image(args.texture), args.source,
                          args.output, alpha=args.alpha, display=args.display)
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))


if __name__ == '__main__':
    main()
