import type { components } from "./schema";

type Schemas = components["schemas"];

export type LoginRequest = Schemas["LoginRequest"];
export type LoginResponse = Schemas["LoginResponse"];
export type UserCreate = Schemas["UserCreate"];
export type UserUpdate = Schemas["UserUpdate"];
export type UserMeResponse = Schemas["UserMeResponse"];
export type OkMessageResponse = Schemas["OkMessageResponse"];

export type RestaurantCreate = Schemas["RestaurantCreate"];
export type RestaurantUpdate = Schemas["RestaurantUpdate"];
export type RestaurantResponse = Schemas["RestaurantResponse"];

export type MyAccessResponse = Schemas["MyAccessResponse"];
export type RoleResponse = Schemas["RoleResponse"];
export type MemberResponse = Schemas["MemberResponse"];
export type InvitationCreate = Schemas["InvitationCreate"];
export type InvitationResponse = Schemas["InvitationResponse"];
export type UserInvitationResponse = Schemas["UserInvitationResponse"];

export type FacilityCreate = Schemas["FacilityCreate"];
export type FacilityUpdate = Schemas["FacilityUpdate"];
export type FacilityResponse = Schemas["FacilityResponse"];

export type TableCreate = Schemas["TableCreate"];
export type TableUpdate = Schemas["TableUpdate"];
export type TableResponse = Schemas["TableResponse"];
export type TableDetailResponse = Schemas["TableDetailResponse"];

export type CategoryCreate = Schemas["CategoryCreate"];
export type CategoryUpdate = Schemas["CategoryUpdate"];
export type CategoryResponse = Schemas["CategoryResponse"];
export type MenuScheduleInput = Schemas["MenuScheduleInput"];
export type MenuScheduleResponse = Schemas["MenuScheduleResponse"];
export type MenuSectionsResponse = Schemas["MenuSectionsResponse"];
export type MenuSectionResponse = Schemas["MenuSectionResponse"];
export type MenuSectionItemResponse = Schemas["MenuSectionItemResponse"];

export type ItemCreate = Schemas["ItemCreate"];
export type ItemUpdate = Schemas["ItemUpdate"];
export type ItemResponse = Schemas["ItemResponse"];

export type PaymentMethodCreate = Schemas["PaymentMethodCreate"];
export type PaymentMethodResponse = Schemas["PaymentMethodResponse"];

export type OrderCreate = Schemas["OrderCreate"];
export type OrderUpdate = Schemas["OrderUpdate"];
export type OrderResponse = Schemas["OrderResponse"];
export type OrderLineResponse = Schemas["OrderLineResponse"];
export type OrderLineUpdate = Schemas["OrderLineUpdate"];
export type KitchenItemResponse = Schemas["KitchenItemResponse"];

export type BillIssueRequest = Schemas["BillIssueRequest"];
export type BarBillIssueRequest = Schemas["BarBillIssueRequest"];
export type BillResponse = Schemas["BillResponse"];
export type BillReceiptResponse = Schemas["BillReceiptResponse"];

export type CustomerCreate = Schemas["CustomerCreate"];
export type CustomerResponse = Schemas["CustomerResponse"];
export type CustomerCreatedResponse = Schemas["CustomerCreatedResponse"];
export type ReservationCreate = Schemas["ReservationCreate"];
export type ReservationUpdate = Schemas["ReservationUpdate"];
export type ReservationResponse = Schemas["ReservationResponse"];
