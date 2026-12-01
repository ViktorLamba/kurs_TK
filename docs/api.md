# REST API

Swagger доступен по адресу /docs, JSON OpenAPI по /openapi.json. Тела POST передаются в JSON. Ошибка параметров возвращает 422, отсутствующий ресурс 404, завершённое задание при попытке отмены 409.

| Метод | Путь после /api | Данные |
|---|---|---|
| GET | /health, /dashboard | Служебный статус и обзор |
| POST | /matrices/generate | method, order, factors, matrix |
| POST | /matrices/validate | Двумерный массив |
| POST | /matrices/import | Объект с полем csv |
| POST | /matrices/export | Настройки матрицы |
| POST | /codes/analyze, /codes/export | Настройки матрицы и family, при экспорте format |
| POST | /encode | code, format, message, length, seed |
| POST | /decode | code, received, format, algorithm |
| POST | /channels/simulate | Параметры кодера, channel и algorithm |
| POST | /experiments, /compare | Настройки одного запуска или объект с массивом runs |
| GET | /experiments | Фильтры family и status |
| GET | /experiments/{id}, /experiments/{id}/status | Запись и прогресс |
| POST | /experiments/{id}/cancel, /experiments/{id}/repeat | Отмена или новый запуск |
| DELETE | /experiments/{id} | Удаление завершённой записи |
| GET | /export/{id}?format=csv | csv, json или pdf |

```sh
curl -X POST http://127.0.0.1:8000/api/experiments \
  -H 'Content-Type: application/json' \
  -d '{"code":{"family":"rm","order":16},"algorithm":"fwht","trials":500,"seed":42}'
```

Поля с настройками по умолчанию можно опустить. Позиции ошибок в API начинаются с нуля. Мягкие отсчёты разделяются пробелами или запятыми, символ ? в жёстком вводе означает стирание.
