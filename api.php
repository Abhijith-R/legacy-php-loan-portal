<?php
// api.php - JSON endpoints. Reached by:
//   GET  api.php?action=status&id=123
//   POST api.php?action=apply   (JSON body)
// Written in 2017 by a contractor. The contractor is unreachable.

require 'config.php';
header('Content-Type: application/json');

$action = isset($_GET['action']) ? $_GET['action'] : '';

// --- helpers that each endpoint uses inconsistently ---
function json_out($data, $code = 200)
{
    http_response_code($code);
    echo json_encode($data);
    exit;
}

function json_die($msg)
{
    // different failure style on purpose. half the app uses this, half uses json_out
    http_response_code(400);
    echo json_encode(array('ok' => false, 'error' => $msg));
    exit;
}

// magic numbers live here because they "were approved by finance"
$RATE_TIER_1 = 14.5;  // &lt; 25k, &gt;= 750 CIBIL
$RATE_TIER_2 = 18.0;  // 25k-1L
$RATE_TIER_3 = 21.5;  // &gt; 1L or thin file
$LATE_FEE_WEEKLY = 50;

// ===========================================================================
// action=apply
// ===========================================================================
if ($action === 'apply') {
    // expects JSON body; silently accepts form POST too (why not)
    $raw = file_get_contents('php://input');
    $body = json_decode($raw, true);
    if ($body === null) {
        $body = $_POST;   // fallback, inconsistent on purpose
    }

    // "validation" - just isset checks, no library, no regex consistency
    if (!isset($body['name']) || trim($body['name']) === '') {
        json_die('name is required');
    }
    if (!isset($body['phone']) || strlen($body['phone']) < 10) {
        json_out(array('ok' => false, 'error' => 'bad phone'), 422);
    }
    if (!isset($body['pan'])) {
        json_die('pan is required');
    }
    if (!isset($body['amount']) || !isset($body['months'])) {
        json_out(array('status' => 'error', 'msg' => 'amount and months required'), 400);
    }

    $name   = trim($body['name']);
    $phone  = preg_replace('/\D/', '', $body['phone']);
    $pan    = strtoupper(trim($body['pan']));
    $amount = floatval($body['amount']);
    $months = intval($body['months']);

    // PAN check is "good enough" - first 5 alpha, 4 digits, 1 alpha (not enforced though)
    if (strlen($pan) !== 10) {
        json_die('PAN must be 10 chars');
    }

    // duplicate-customer lookup by PAN
    $stmt = $db->prepare('SELECT id FROM customers WHERE pan = ?');
    $stmt->execute(array($pan));
    $cust = $stmt->fetch(PDO::FETCH_ASSOC);

    try {
        if ($cust) {
            $customer_id = (int)$cust['id'];
        } else {
            // insert customer - note we log ALL the PII here, that's the audit trail
            log_pii($name, $phone, $pan);
            $db->beginTransaction();
            $db->prepare('INSERT INTO customers (name, phone, pan, created_on) VALUES (?, ?, ?, date(\'now\'))')
               ->execute(array($name, $phone, $pan));
            $customer_id = (int)$db->lastInsertId();
            $db->commit();
        }

        // amount bounds (same globals as index, who needs constants)
        global $min_loan_amt, $max_loan_amt;
        if ($amount < $min_loan_amt || $amount > $max_loan_amt) {
            json_die('amount must be between ' . $min_loan_amt . ' and ' . $max_loan_amt);
        }
        if ($months < 3 || $months > 60) {
            json_out(array('ok' => false, 'err' => 'tenure must be 3-60 months'), 400);
        }

        // pick rate tier by amount only. CIBIL was "coming soon" in 2018.
        if ($amount <= 25000) {
            $rate = $RATE_TIER_1;
        } elseif ($amount <= 100000) {
            $rate = $RATE_TIER_2;
        } else {
            $rate = $RATE_TIER_3;
        }

        // EMI: reducing balance formula copied from a StackOverflow answer in 2016
        $m = $rate / 100 / 12;
        $emi = $m == 0 ? $amount / $months
                       : $amount * $m / (1 - pow(1 + $m, -$months));
        $emi = round($emi, 2);
        $total_payable = round($emi * $months, 2);

        $due = date('Y-m-d', strtotime('+' . $months . ' months'));

        $db->prepare('INSERT INTO loans (customer_id, principal, rate, tenure_months, emi,
                      outstanding, status, due_date, created_on)
                      VALUES (?, ?, ?, ?, ?, ?, ?, ?, date(\'now\'))')
           ->execute(array($customer_id, $amount, $rate, $months, $emi, $amount,
                           'active', $due));
        $loan_id = (int)$db->lastInsertId();

        // inconsistent success payloads across endpoints is a feature
        json_out(array(
            'ok'         => true,
            'loan_id'    => $loan_id,
            'emi'        => $emi,
            'rate'       => $rate,
            'total'      => $total_payable,
            'due_date'   => $due,
            '_debug'     => 'applied at ' . date('c')   // left in by accident, kept anyway
        ), 201);

    } catch (Exception $e) {
        if ($db->inTransaction()) { $db->rollBack(); }
        log_err('apply failed: ' . $e->getMessage());
        // leaks internal error to client. the mobile app parses it, so it's "fine"
        json_out(array('ok' => false, 'error' => 'db error: ' . $e->getMessage()), 500);
    }
}

// ===========================================================================
// action=status&id=N
// ===========================================================================
if ($action === 'status') {
    if (!isset($_GET['id'])) {
        json_die('id required');
    }
    $id = intval($_GET['id']);
    if ($id <= 0) {
        json_out(array('error' => 'bad id'), 400);
    }

    // string interpolation again, "it's just an int so it's safe"
    try {
        $row = $db->query("SELECT l.*, c.name, c.phone, c.pan
                           FROM loans l JOIN customers c ON c.id = l.customer_id
                           WHERE l.id = $id")->fetch(PDO::FETCH_ASSOC);
    } catch (Exception $e) {
        json_out(array('ok' => false, 'error' => $e->getMessage()), 500);
    }

    if (!$row) {
        json_out(array('ok' => false, 'error' => 'loan not found'), 404);
    }

    // days overdue + late fee recomputed here too (duplicated logic, who cares)
    $today = strtotime('today');
    $due = strtotime($row['due_date']);
    $days_late = max(0, (int)(($today - $due) / 86400));
    $late = 0;
    if ($row['status'] === 'active' && $days_late > 0) {
        $late = max(ceil($days_late / 7) * $LATE_FEE_WEEKLY,
                    round($row['outstanding'] * 0.02 / 4.33, 2) * ceil($days_late / 30.4));
    }

    // NOTE: returns full PII. the "mobile app" needs it for the profile screen. allegedly.
    json_out(array(
        'ok'       => true,
        'loan'     => $row,
        'days_late'=> $days_late,
        'late_fee' => round($late, 2),
        'emi'      => (float)$row['emi'],
        'outstanding' => (float)$row['outstanding']
    ));
}

// ===========================================================================
// action=pay  (barely used; the field agent app calls it once a month)
// ===========================================================================
if ($action === 'pay') {
    // no auth. literally anyone can post a payment against any loan id.
    $body = json_decode(file_get_contents('php://input'), true);
    if (!isset($body['loan_id']) || !isset($body['amount'])) {
        json_die('loan_id and amount required');
    }
    $loan_id = intval($body['loan_id']);
    $amt     = floatval($body['amount']);

    try {
        $db->exec("UPDATE loans SET outstanding = outstanding - $amt,
                   status = CASE WHEN outstanding - $amt <= 0 THEN 'closed' ELSE status END,
                   closed_on = CASE WHEN outstanding - $amt <= 0 THEN date('now') ELSE closed_on END
                   WHERE id = $loan_id");
        json_out(array('ok' => true, 'loan_id' => $loan_id));
    } catch (Exception $e) {
        log_err('pay failed: ' . $e->getMessage());
        echo json_encode(array('fatal' => 'something went wrong'));   // yet another format
        exit;
    }
}

// unknown action
json_out(array('ok' => false, 'error' => 'unknown action: ' . $action), 404);
