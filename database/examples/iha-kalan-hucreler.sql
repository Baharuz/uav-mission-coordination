-- psql değişkenleri: run_id, serial, handoff_mode (closed veya open).
-- Kalıcı hücre kimliği (mission_id, cell_row, cell_column) bileşik anahtarıdır.
SELECT c.mission_id AS run_id, d.serial_number AS previous_owner,
       c.cell_row, c.cell_column, c.visit_order,
       :'handoff_mode' AS handoff_mode,
       CASE WHEN :'handoff_mode' = 'open' THEN 'ready_for_transfer'
            ELSE 'pending_original_owner' END AS disposition
FROM sitl_mission_cells c
JOIN drones d ON d.id = c.drone_id
WHERE c.mission_id = :run_id AND d.serial_number = :'serial'
  AND c.visited_at IS NULL
ORDER BY c.visit_order;
