import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { Card } from "../components/ui";

export default function ImportPage() {
  const nav = useNavigate();
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const upload = async () => {
    if (!file) return;
    if (!confirm("Повторная загрузка заменит все данные стада данными из файла. Журнал изменений и пользователи сохранятся. Продолжить?")) return;
    setBusy(true);
    setError("");
    try {
      const fd = new FormData();
      fd.append("file", file);
      await api.upload("/api/imports", fd);
      nav("/quality");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <div className="page-head"><div><h1>Загрузка данных из Excel</h1><p>Первичный перенос истории из таблиц служб комплекса</p></div></div>
      <div className="grid g2">
        <Card title="Файл выгрузки">
          <div className="stack">
            <input type="file" accept=".xlsx" onChange={(e) => setFile(e.target.files?.[0] ?? null)} aria-label="Файл Excel" />
            {error && <div className="alert red">{error}</div>}
            <button className="btn primary" disabled={!file || busy} onClick={upload} style={{ alignSelf: "flex-start" }}>
              {busy ? "Переносим… (около 15 секунд)" : "Загрузить и перенести"}
            </button>
          </div>
        </Card>
        <Card title="Какой файл подходит">
          <ul className="small" style={{ margin: 0, paddingLeft: 18, lineHeight: 1.7 }}>
            <li>Книга Excel с листами: Реестр, Осеменения, Отёлы, Контрольные дойки, Ветжурнал, Ветмероприятия, Перемещения, Выбытие, Быки.</li>
            <li>Колонки ищутся по названию, поэтому их порядок может отличаться.</li>
            <li>Даты принимаются в форматах 08.06.2022, 08.06.22, 08/06/2022 и как даты Excel. ИНЖ — в любой записи (KZT…, «KZ T1 …», «T…»).</li>
            <li>Строки с ошибками не теряются: они попадают в журнал замечаний с номером листа и строки.</li>
          </ul>
        </Card>
      </div>
    </>
  );
}
