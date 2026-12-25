name: Pull request
description: Описание изменений ZGeo-GS
body:
  - type: textarea
    id: summary
    attributes:
      label: Что изменено
      description: Кратко перечислите изменения и связанные issue.
    validations:
      required: true
  - type: textarea
    id: testing
    attributes:
      label: Как проверено
      placeholder: |
        - [ ] ruff
        - [ ] compileall
        - [ ] unittest discover / coverage
        - [ ] offscreen QGIS smoke (QGIS 3 и QGIS 4)
        - [ ] build_zip.py
    validations:
      required: true
  - type: checkboxes
    id: checklist
    attributes:
      label: Чек-лист
      options:
        - label: Новые строки интерфейса локализованы в i18n.py (Ru/En)
          required: true
        - label: Добавлены или обновлены тесты
          required: true
        - label: Обновлены CHANGELOG.md, README.md и metadata.txt при необходимости
          required: true
        - label: Взаимодействие с GeoServer только через REST API/OWS
          required: true
